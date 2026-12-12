"""UI-independent world, turn processing, and display state for one game."""

from __future__ import annotations

import copy
from collections import deque
from dataclasses import dataclass, field

from . import defs as d
from . import game_engine as engine
from . import stage8, stage9
from .arlq import GameConfig
from .game_events import (Combat, EntityRef, Escaped, FloorChanged, GameEvent, IrisRation,
                          PlayerRespawned, Rewound, _emit)
from .i18n import t
from .iris_dialogue import IrisChatter
from .display import stage_target_floors
from .pathfinding import is_route_floor
from .utils import rand, zip_strict


Location = tuple[int, d.Point]


def stage_start_message(stage_num: int) -> tuple[int, str]:
    ticks, text = d.STAGE_START_MESSAGES[stage_num]
    return ticks, engine.trp(text, 1) if text else ""


@dataclass
class TurnResult:
    consumed: bool
    message: tuple[int, str] | None
    stop_repeat: bool
    floor_before: int
    floor_after: int
    events: list[GameEvent] = field(default_factory=list)
    # The movement input of a consumed turn, whether or not the player moved
    # (a wall or a lost fight keeps it in place); None when no turn passed.
    move: tuple[int, int] | None = None


class GameSession:
    """Own a game without polling input or running a display loop."""

    def __init__(
        self,
        stage_num: int = 3,
        config: GameConfig | None = None,
        *,
        seed_str="",
        trace=None,
        debug_show_entities=False,
    ):
        # Keep the existing builders in game_engine so their callers and test
        # substitutions keep using the same implementations.
        self.config = config if config is not None else GameConfig()
        self.stage_num = stage_num
        self.initial_seed = rand.get_seed()
        self.single_floor_stage = stage_num in (1, 2)
        self.stage8: stage8.Stage8State | None = None
        self.juggernaut = None
        self.construction = None
        self.juggernaut_seen_rooms: dict[int, set[d.Point]] = {}
        if self.single_floor_stage:
            self.floors, self.player = engine.build_single_floor(self.config, stage_num)
        elif stage_num == 6:
            self.floors, self.player = engine.stage6.build(self.config)
        elif stage_num == 5:
            self.floors, self.player = engine.stage5.build_member_trial()
        elif stage_num == 7:
            self.floors, self.player = engine.stage7.build(self.config)
        elif stage_num == 8:
            self.floors, self.player, self.stage8 = stage8.build()
        elif stage_num == 9:
            self.floors, self.player, self.juggernaut = stage9.build()
            self.construction = stage9.Construction()
        else:
            self.floors, self.player = engine.build(
                self.config.corridor_h_width,
                self.config.corridor_v_width,
                stage_num,
            )
        for floor_data in self.floors:
            floor_data.place_wall_torch_decor()
            floor_data.update_outer_wall_decor()
        self.player.known_monsters = set(d.INITIALLY_KNOWN_MONSTERS)
        self.player.boss_defeated = False
        self.player.dungeon_core_destroyed = False
        self.player.treasure_collected = False

        self.seed_str = seed_str
        self.trace = trace
        self.debug_show_entities = debug_show_entities
        self.phase = "playing"
        self.outcome = None
        # Set once the core's calamity is shown at the Stage 6 time limit.
        self.core_ran_wild = False
        # Stage 7: Iris escaped with no shard found since the last escape.
        self.mission_dismissed = False
        # Iris caught a starving player: they lie collapsed with her line
        # shown until the next movement input, which restores their LP.
        self.iris_rescue_pending = False
        self.iris_chatter = IrisChatter()
        self.replay_context = (
            engine.ReplayContext(self.stage_num, self.initial_seed, self.config)
            if not self.single_floor_stage and self.juggernaut is None and self.stage8 is None
            else None
        )
        self.game_start_turn = 0
        self.loop_anchor_turn = 0
        self.has_rewound = False
        self.floor = [0]
        self.checkpoint = [self.floors[0].up]
        self.player.current_floor = 0
        self.operation_path: list[tuple[int, d.Point]] = [
            (self.floor[0], (self.player.x, self.player.y))
        ]
        self.loop_trail_by_floor: dict[int, set[d.Point]] = {}
        self.loop_trail_expires_at = 0
        self.bridgehead_path: list[Location] = []
        self.last_expedition_path: dict[int, set[d.Point]] = {}
        self.last_expedition_dark: dict[int, set[d.Point]] = {}
        if self.trace is not None:
            self.trace.set_start_state(self.player, self.floor[0])
        self.trace_seen_recorded = (
            [engine.deepcopy(floor_data.seen) for floor_data in self.floors]
            if self.trace is not None
            else []
        )
        self.trace_known_monsters_recorded = set(self.player.known_monsters)
        self.queue: engine.Counter[tuple[int, str]] = engine.Counter()
        self.turn = 0
        self.message = stage_start_message(self.stage_num)
        self._iris_intro_pending = stage_num == 7
        # Two-floor view (presentation only, never traced). A UI that
        # can stack two floors sets floor_pair_view; see
        # docs/stage7-two-floor-view-spec.md.
        self.floor_pair_view = False
        self._pair_top = 0
        self._pair_last_floor = self.floor[0]
        # A pair shown with Shift+Up/Down that does not hold the player's
        # floor; cleared by the next turn.
        self._pair_browse_top: int | None = None

    def floor_pair_top(self) -> int:
        """The upper floor of the shown pair, following the player's floor:
        it changes only when the player leaves the pair, and then pairs the
        new floor with its neighbor on the side the player came from."""
        current = self.floor[0]
        if current not in (self._pair_top, self._pair_top + 1):
            top = current - 1 if current > self._pair_last_floor else current
            self._pair_top = max(0, min(len(self.floors) - 2, top))
        self._pair_last_floor = current
        return self._pair_top

    def shows_floor_pairs(self) -> bool:
        return self.floor_pair_view and self.stage_num in d.SEAM_STAGES and len(self.floors) > 1

    def shift_floor_pair(self, dy: int) -> None:
        """Show the pair one floor up or down (Shift+Up/Down). A pair that
        holds the player's floor stays shown; any other pair is shown only
        until the next turn."""
        shown = self._pair_browse_top
        if shown is None:
            shown = self.floor_pair_top()
        top = max(0, min(len(self.floors) - 2, shown + dy))
        if self.floor[0] in (top, top + 1):
            self._pair_top = top
            self._pair_last_floor = self.floor[0]
            self._pair_browse_top = None
        else:
            self._pair_browse_top = top

    def end_floor_pair_browse(self) -> None:
        self._pair_browse_top = None

    def advance_message(self) -> None:
        self.message = engine.tick_message(self.message)
        if self._iris_intro_pending and not self.message[1]:
            self._iris_intro_pending = False
            self.message = (engine.MESSAGE_TICKS - 1, engine.iris_v2.line("join"))

    @property
    def floor_index(self):
        return self.floor[0]

    @property
    def floor_count(self):
        return len(self.floors)

    def _observe_world(self) -> list[list[int]]:
        if self.stage8 is not None:
            return stage8.visible_mask()
        floor = self.floor[0]
        visible = engine.observe_world(self.floors, self.player, floor, self.config.torch_radius)
        if self.juggernaut is not None:
            self.juggernaut_seen_rooms.setdefault(floor, set()).update(stage9.rooms_in_fov(visible))
        return visible

    def view(self, view_floor=None, *, map_mode=False, farthest_preview=False):
        """Build draw_stage arguments, updating discoveries during play."""
        if view_floor is None:
            view_floor = self.floor[0]
        if (self._pair_browse_top is not None and view_floor == self.floor[0]
                and self.shows_floor_pairs()):
            # Neither floor holds the player: the upper one leads.
            top = self._pair_browse_top
            options = self.view(top, map_mode=map_mode)
            options["companion"] = self.view(top + 1, map_mode=map_mode)
            options["companion_above"] = False
            return options
        current = self.floors[self.floor[0]]
        display_floor = self.floors[view_floor]
        if self.stage8 is not None:
            cur = stage8.visible_mask()
        elif self.phase == "playing":
            cur = self._observe_world()
        else:
            cur = engine.get_torched(self.player, self.config.torch_radius)
        floor_view = view_floor != self.floor[0]
        show_entities = self.debug_show_entities or map_mode
        reachable_cells: set[d.Point] = set()
        if farthest_preview and not floor_view:
            reachable_cells = engine.reachable_known_cells(
                current.field,
                current.seen,
                cur,
                current.entities,
                self.player,
                {
                    (x, y)
                    for y, row in enumerate(current.field)
                    for x, cell in enumerate(row)
                    if cell == d.CHAR_D_GATE
                },
            )
        render_entities = [self.player, *display_floor.entities]
        torched = display_floor.seen
        if self.core_ran_wild:
            # Shown from then on, found or not.
            core = self._dungeon_core(view_floor)
            if core is not None:
                shown = copy.copy(core)
                shown.active = True
                render_entities = [shown if entity is core else entity
                                   for entity in render_entities]
                torched = [list(row) for row in torched]
                torched[core.y][core.x] = 1
        known_types = self.player.known_monsters
        no_current_visibility = [
            [0] * len(display_floor.field[0]) for _ in display_floor.field
        ]
        stage_draw_options = engine._stage_draw_options(
            self.stage_num,
            self.floors,
            view_floor,
            self.single_floor_stage,
            show_floor_label=self.phase == "playing",
        )
        if stage_draw_options:
            stage_draw_options["floor_view"] = floor_view
        options = dict(
            turn=self.turn,
            game_start_turn=self.game_start_turn if self.has_rewound else None,
            player=self.player,
            entities=render_entities,
            field=engine._field_for_display(self.floors, view_floor, self.player),
            cur_torched=no_current_visibility if floor_view else cur,
            torched=torched,
            known_types=known_types,
            show_entities=show_entities,
            debug_show_entities=self.debug_show_entities,
            stage_num=self.stage_num,
            message=self.message[1],
            checkpoint=self.checkpoint[0],
            decor=display_floor.decor,
            respawn_glows=engine.respawn_glow_cells(display_floor),
            target_floors=stage_target_floors(self.floors, self.player, self.stage_num),
            d_gates=display_floor.d_gates,
            reachable_cells=reachable_cells,
            loop_trail_markers=(
                self.last_expedition_path.get(view_floor, set())
                | (self.loop_trail_by_floor.get(view_floor, set())
                   if self.turn < self.loop_trail_expires_at else set())
            ),
            **stage_draw_options,
        )
        if self.stage8 is not None:
            options["checkpoint"] = None
            options["juggernaut_glyphs"] = self.stage8.glyphs()
            options["mini_juggernauts"] = self.stage8.bodies(display_floor.field)
            options["juggernaut_route"] = (
                self.stage8.route(display_floor.field) if self.phase == "playing" else ()
            )
            options["barricade_glyphs"] = self.stage8.barricade_glyphs(display_floor.field)
        if self.juggernaut is not None and self.construction is not None:
            if not self.player.juggernaut_defeated:
                options["juggernaut_glyphs"] = stage9.glyphs(self.juggernaut, view_floor)
                options["juggernaut_body"] = stage9.body(self.juggernaut, view_floor)
                options["juggernaut_route"] = stage9.route_on_floor(
                    self.juggernaut, view_floor, stage9.terrain(self.floors),
                    self.juggernaut_seen_rooms,
                )
            options["barricade_glyphs"] = self.construction.glyphs(
                display_floor, view_floor, d.has_member(self.player, d.MEMBER_MASON),
            )
        dark = self.last_expedition_dark.get(view_floor)
        if dark:
            options["dim_trail_markers"] = dark
        if view_floor == self.floor[0] and self.shows_floor_pairs():
            top = self.floor_pair_top()
            other = top + 1 if top == view_floor else top
            options["companion"] = self.view(other, map_mode=map_mode)
            options["companion_above"] = other < view_floor
        if self.phase == "game_over":
            options["extra_keys"] = True
            options["floor_view"] = floor_view
            options.pop("d_gates")
            options.pop("reachable_cells")
            if self.stage_num != 7 or not options["loop_trail_markers"]:
                options.pop("loop_trail_markers")
        return options

    def _dungeon_core(self, floor_index):
        for entity in self.floors[floor_index].entities:
            if (isinstance(entity, d.Monster)
                    and entity.tribe.char == d.CHAR_DUNGEON_CORE):
                return entity
        return None

    def stage8_intro(self):
        """Pre-explosion view, post-explosion view, machine cell, and breached
        openings for Stage 8's opening skit, or None on other stages."""
        if self.stage8 is None:
            return None
        before_view = self.view(0)
        before_view["field"] = stage8.intro_field(self.floors[0].field)
        if before_view.get("decor") is not None:
            before_decor = [row.copy() for row in before_view["decor"]]
            before_decor[stage8.MACHINE_POS[1]][stage8.MACHINE_POS[0]] = d.DECOR_NONE
            before_view["decor"] = before_decor
        before_view["juggernaut_route"] = ()
        before_view["barricade_glyphs"] = stage8.intro_barricade_glyphs()
        before_view["message"] = engine.trp("-- The lab device begins to overheat!", 7)
        after_view = self.view(0)
        return (
            before_view,
            after_view,
            stage8.MACHINE_POS,
            stage8.BREACHED_OPENINGS,
        )

    def core_calamity(self):
        """Where the Dungeon Core ran wild at the Stage 6 time limit, as its
        cell and the view of its floor, or None."""
        if self.outcome != "time_up":
            return None
        for index in range(len(self.floors)):
            core = self._dungeon_core(index)
            if core is not None:
                self.core_ran_wild = True
                return (core.x, core.y), self.view(index)
        return None

    def _at_bridgehead(self, location: Location) -> bool:
        floor, point = location
        return engine.bridgehead.in_bridgehead(self.floors[floor], point)

    def _record_expedition_point(self, location: Location) -> None:
        if not self.bridgehead_path or self.bridgehead_path[-1] != location:
            self.bridgehead_path.append(location)

    def _finish_expedition(self) -> None:
        points = [
            location for location in self.bridgehead_path if not self._at_bridgehead(location)
        ]
        self.bridgehead_path = []
        if not points:
            return
        bx, by = self.floors[0].bridgehead
        height = len(self.floors[0].field) - 1

        def distance(location: Location, left: int = bx) -> int:
            floor, (x, y) = location
            return abs(x - left) + abs(y + floor * height - by)

        # A short trip, such as a misstep out and straight back, keeps the
        # previous trail. The bridgehead is two cells wide.
        if max(min(distance(p), distance(p, bx + 1)) for p in points) < d.STAGE7_TRAIL_MIN_DISTANCE:
            return
        midpoint = max(range(len(points)), key=lambda i: (distance(points[i]), i))
        outbound: dict[int, set[d.Point]] = {}
        returning: dict[int, set[d.Point]] = {}
        for index, (floor, point) in enumerate(points):
            target = outbound if index <= midpoint else returning
            target.setdefault(floor, set()).add(point)
        self.last_expedition_path = {
            floor: outbound.get(floor, set()) | returning.get(floor, set())
            for floor in outbound.keys() | returning.keys()
        }
        self.last_expedition_dark = {
            floor: points - returning.get(floor, set())
            for floor, points in outbound.items()
        }

    def return_direction(self) -> d.Point | None:
        """Find the first step of a shortest walk over the last expedition's cells."""
        start = (self.floor[0], (self.player.x, self.player.y))
        if self.stage_num != 7 or start[1] not in self.last_expedition_path.get(start[0], ()):
            return None
        pending = deque([(start, None)])
        visited = {start}
        while pending:
            location, first_move = pending.popleft()
            for move in ((0, -1), (-1, 0), (1, 0), (0, 1)):
                destination = self._expedition_neighbor(location, move)
                if destination is None or destination in visited:
                    continue
                if self._at_bridgehead(destination):
                    return first_move or move
                visited.add(destination)
                pending.append((destination, first_move or move))
        return None

    def _expedition_neighbor(self, location: Location, move: d.Point) -> Location | None:
        floor, (x, y) = location
        dx, dy = move
        current = self.floors[floor]
        if engine.stage7.pushes_across_seam(current, (x, y), move):
            nx, ny = x, y
        else:
            nx, ny = x + dx, y + dy
            if not (0 <= ny < len(current.field) and 0 <= nx < len(current.field[ny])):
                return None
            cell = current.field[ny][nx]
            if cell not in engine.PLAYER_PASSABLE_CELLS or (
                cell == d.CHAR_D_GATE and not d.has_member(self.player, d.MEMBER_DUNGEON_EXPLORER)
            ):
                return None
            point = (nx, ny)
            if (
                point not in self.last_expedition_path.get(floor, ())
                and not self._at_bridgehead((floor, point))
            ):
                return None
        if engine.stage7.pushes_across_seam(current, (nx, ny), move):
            floor += dy
            if not 0 <= floor < len(self.floors):
                return None
            ny = 0 if dy > 0 else engine.stage7.south_edge_y(self.floors[floor])
        point = (nx, ny)
        if self._at_bridgehead((floor, point)) or point in self.last_expedition_path.get(floor, ()):
            return floor, point
        return None

    def step(
        self,
        move,
        *,
        repeat=False,
        auto_repeat_stop=True,
        mouse_move=False,
        mouse_target=None,
        map_mode=False,
        collect_events=True,
    ):
        """Resolve a turn, optionally collecting presentation events.

        Disabling collection leaves gameplay unchanged.
        """
        floor_before = self.floor[0]
        if move != (0, 0):
            self._pair_browse_top = None
        if self.iris_rescue_pending and self.phase == "playing" and move != (0, 0):
            self.iris_rescue_pending = False
            self.player.lp = d.IRIS_RATION_LP
            self.message = (-1, "")
            return TurnResult(False, self.message, True, floor_before, floor_before)
        if self.phase == "playing" and self.player.lp <= 0 and not self.iris_rescue_pending:
            self._finish()
        if self.phase != "playing" or move == (0, 0):
            return TurnResult(False, self.message, False, floor_before, floor_before)
        if self.stage8 is not None:
            return self._step_stage8(
                move,
                repeat=repeat,
                auto_repeat_stop=auto_repeat_stop,
                mouse_move=mouse_move,
                mouse_target=mouse_target,
                collect_events=collect_events,
            )
        stop_repeat = False
        events: list[GameEvent] | None = [] if collect_events else None
        # Iris's chatter needs the turn's events even when the caller
        # does not ask for them.
        iris_events: list[GameEvent] = [] if events is None else events
        # Discovery must also advance when no renderer calls view().
        self._observe_world()
        current = self.floors[self.floor[0]]
        if mouse_move:
            nx, ny = self.player.x + move[0], self.player.y + move[1]
            field = engine._field_for_display(self.floors, self.floor[0], self.player)
            valid = 0 <= ny < len(field) and 0 <= nx < len(field[ny])
            if valid:
                valid = (nx, ny) == mouse_target or is_route_floor(
                    field[ny][nx], d.has_member(self.player, d.MEMBER_DUNGEON_EXPLORER),
                    allow_golem_wall=d.has_member(self.player, d.MEMBER_ROGUE),
                    allow_barricade=d.has_member(self.player, d.MEMBER_MASON),
                )
            if not valid:
                return TurnResult(False, self.message, True, floor_before, floor_before)
        show_entities = self.debug_show_entities or map_mode
        known_types = self.player.known_monsters
        # Dialogue remains visible through non-movement UI actions.
        if self.message[0] == -2:
            self.message = (-1, "")
        message_at_start = self.message
        rogue_spotted_danger = False
        if d.has_member(self.player, d.MEMBER_ROGUE):
            destination = (self.player.x + move[0], self.player.y + move[1])
            if engine.stage56.rogue_danger(current, destination):
                rogue_spotted_danger = True
                if self.replay_context is not None:
                    self.replay_context.rogue_checks.setdefault(
                        len(self.replay_context.operations), []
                    ).append(destination)
                stop_repeat = True
                self.message = (
                    5,
                    engine.trp("-- Rogue spotted danger. Movement repeat stopped.", 5),
                )
        repeat_stop_enabled = auto_repeat_stop
        juggernaut_cells = (
            {point for point, _ in stage9.glyphs(self.juggernaut, self.floor[0])}
            if self.juggernaut is not None and not self.player.juggernaut_defeated
            else set()
        )
        next_point = (self.player.x + move[0], self.player.y + move[1])
        if (
            repeat_stop_enabled
            and not rogue_spotted_danger
            and repeat
            and (
                (next_point in juggernaut_cells and not (mouse_move and mouse_target == next_point))
                or engine.should_stop_movement_repeat(
                    move,
                    current,
                    self.player,
                    show_all_entities=show_entities,
                    known_types=known_types,
                    **({"mouse_move": True} if mouse_move else {}),
                    **({"allow_target": True} if mouse_move and mouse_target == next_point else {}),
                )
            )
        ):
            return TurnResult(False, self.message, True, floor_before, floor_before)
        if self.trace is not None:
            key = engine.DIR_TO_KEY.get(move)
            if key is None:
                raise RuntimeError(
                    "--trace does not support non-cardinal (e.g. diagonal joystick) movement"
                )
            self.trace.begin_turn(key)
        if self.replay_context is not None:
            self.replay_context.save_snapshot(
                len(self.replay_context.operations),
                self.floors,
                self.player,
                self.floor,
                self.checkpoint,
                self.queue,
            )
            self.replay_context.prune_snapshots(self.game_start_turn)
            self.replay_context.operations.append(move)
            self.game_start_turn += 1
            self.replay_context.turn_to_operation[self.game_start_turn] = len(
                self.replay_context.operations
            )
        repeat_stop_reasons: set[str] | None = (
            set() if repeat_stop_enabled or self.stage_num == 5 else None
        )
        floor_before_step = self.floor[0]
        point_before_step = (self.player.x, self.player.y)
        terrain_to_clear = None
        if self.construction is not None:
            nx = self.player.x + move[0]
            ny = self.player.y + move[1]
            if (
                0 <= ny < len(current.field) and 0 <= nx < len(current.field[ny])
                and current.field[ny][nx] in (
                    d.CHAR_WALL, d.CHAR_GOLEM_WALL, d.CHAR_HIDDEN_D_GATE, d.CHAR_CALTROP,
                )
            ):
                terrain_to_clear = (nx, ny)
        lp_before_step = self.player.lp
        iris_start = self.iris_chatter.start_turn(self.player, self.floor[0])
        step_result = engine._process_multi_floor_turn(
            move,
            self.floors,
            self.player,
            self.floor,
            self.checkpoint,
            self.queue,
            self.turn,
            stage_num=self.stage_num,
            trace=self.trace,
            repeat_stop_reasons=repeat_stop_reasons,
            events=iris_events,
            torch_radius=self.config.torch_radius,
            juggernaut=self.juggernaut,
            **({"mouse_move": True} if mouse_move else {}),
        )
        if mouse_move and (self.player.lp < lp_before_step or self.floor[0] != floor_before_step):
            stop_repeat = True
        if self.replay_context is not None:
            self.operation_path.append((self.floor[0], (self.player.x, self.player.y)))
        if self.stage_num == 7:
            landed = (self.floor[0], (self.player.x, self.player.y))
            respawned = any(isinstance(event, PlayerRespawned) for event in iris_events)
            if self.bridgehead_path or respawned or not self._at_bridgehead(landed):
                for event in iris_events:
                    if isinstance(event, FloorChanged) and event.exit_point is not None:
                        self._record_expedition_point((event.floor, event.exit_point))
                    elif isinstance(event, PlayerRespawned):
                        self._record_expedition_point((event.floor, event.origin))
                        self._record_expedition_point((event.floor, event.destination))
                self._record_expedition_point(landed)
        if repeat_stop_reasons and (
            repeat_stop_enabled or "member_dialogue" in repeat_stop_reasons
        ):
            stop_repeat = True
        if isinstance(step_result, engine._RewindRequest):
            assert self.replay_context is not None, (
                "Loop contact requires recorded inputs"
            )
            operation_count = len(self.replay_context.operations)
            rewind_turn, rewind_operation = self.replay_context.prepare_loop_rewind(
                self.game_start_turn, self.loop_anchor_turn
            )
            self.loop_trail_by_floor.clear()
            self.loop_trail_expires_at = self.turn + d.LOOP_TRAIL_TURNS + 1
            for trail_floor, position in self.operation_path[
                rewind_operation + 1 : operation_count + 1
            ]:
                self.loop_trail_by_floor.setdefault(trail_floor, set()).add(position)
            transition_message = engine.trp(
                "-- Time folds back to the beginning of the recorded past.", 9
            )
            rewind_message = engine._rewind(
                self.floors,
                self.player,
                self.floor,
                self.checkpoint,
                self.queue,
                self.replay_context,
                operation_count=operation_count,
                loop_floor_index=step_result.floor_index,
            )
            self.operation_path[operation_count] = (
                self.floor[0],
                (self.player.x, self.player.y),
            )
            if self.stage_num == 7 and self.bridgehead_path:
                self._record_expedition_point(
                    (self.floor[0], (self.player.x, self.player.y))
                )
            # Rewind contacts still reach the normal turn-end LP decrement.
            self.player.lp += d.movement_lp_cost(self.player)
            self.replay_context.anchor_loop_rewind(rewind_turn)
            self.game_start_turn = rewind_turn
            # The turn mapping now points to this contact, preserving its
            # respawn and earlier rewinds when returning to the anchor again.
            self.loop_anchor_turn = rewind_turn
            self.has_rewound = True
            _emit(
                iris_events,
                Rewound(
                    step_result.floor_index,
                    transition_message,
                    {
                        index: set(points)
                        for index, points in self.loop_trail_by_floor.items()
                    },
                ),
            )
            event_message: tuple[int, str] | None = (5, rewind_message)
        else:
            event_message = step_result
        # A stair contact can change the player's floor during the step. Keep
        # floor_after in sync so the next frame shows the new floor.
        self.player.current_floor = self.floor[0]
        if event_message is not None and (
            event_message[0] == -2
            or engine.prefer_event_message(self.message[1], event_message[1])
            == event_message[1]
        ):
            self.message = event_message
        if self.trace is not None:
            self.trace.set_player(self.player, floor_index=self.floor[0])
            seen_added_count = sum(
                1
                for floor_data, previous_seen in zip_strict(
                    self.floors, self.trace_seen_recorded
                )
                for y, row in enumerate(floor_data.seen)
                for x, is_seen in enumerate(row)
                if is_seen and not previous_seen[y][x]
            )
            self.trace.record_state_changes(
                seen_added_count,
                list(self.player.known_monsters - self.trace_known_monsters_recorded),
            )
            self.trace_seen_recorded = [
                engine.deepcopy(floor_data.seen) for floor_data in self.floors
            ]
            self.trace_known_monsters_recorded = set(self.player.known_monsters)
        self.turn += 1
        move_cost = d.movement_lp_cost(self.player)
        if self.juggernaut is not None:
            assert self.construction is not None
            point = (self.player.x, self.player.y)
            construction_message = None
            if point != terrain_to_clear:
                construction_message = self.construction.advance(
                    self.floors, self.player, self.juggernaut, floor_before_step, point_before_step
                )
            before = self.juggernaut.position
            respawned_in_turn = self.floors[self.floor[0]].player_respawn_glow is not None
            contact = (
                not respawned_in_turn
                and (self.floor[0] != floor_before_step or point != point_before_step)
                and any(point == cell for cell, _ in stage9.glyphs(self.juggernaut, self.floor[0]))
            )
            contact_attack = self.juggernaut.level if contact else None
            player_attack = d.current_player_attack(self.player)
            action = ""
            if contact_attack is None or player_attack < contact_attack:
                breaking = set(self.juggernaut.breaking)
                action = self.juggernaut.advance(stage9.terrain(self.floors), self.turn)
                if breaking and not self.juggernaut.breaking:
                    self.construction.finish_breach(self.floors, breaking)
            if self.juggernaut.reached_surface:
                self.player.lp -= move_cost
                if self.trace is not None:
                    self.trace.add_world_event({"type": "juggernaut_reached_surface"})
                    self.trace.set_turn_end_lp(self.player.lp)
                    self.trace.commit_turn()
                self._finish()
                return TurnResult(True, self.message, True, floor_before, self.floor[0], events or [], move)
            if contact_attack is None and self.juggernaut.position != before and any(
                point == cell for cell, _ in stage9.glyphs(self.juggernaut, self.floor[0])
            ):
                contact_attack = self.juggernaut.level
            if contact_attack is not None and player_attack >= contact_attack:
                self.player.juggernaut_defeated = True
                if events is not None:
                    cells = stage9.glyphs(self.juggernaut, self.floor[0])
                    origin = (
                        self.juggernaut.position[0],
                        self.juggernaut.position[1] - self.floor[0] * stage9.FLOOR_STRIDE,
                    )
                    boss_at = origin if any(cell == origin for cell, _ in cells) else point
                    events.append(Combat(
                        self.floor[0], point_before_step,
                        [(EntityRef(-1, glyph, "juggernaut"), cell) for cell, glyph in cells],
                        True, 0, boss_at=boss_at,
                    ))
                self.player.lp -= move_cost
                if self.trace is not None:
                    self.trace.add_world_event({"type": "juggernaut_defeated", "attack": contact_attack})
                    self.trace.set_turn_end_lp(self.player.lp)
                    self.trace.commit_turn()
                self._finish()
                return TurnResult(True, self.message, True, floor_before, self.floor[0], events or [], move)
            stage9.spawn_knight(self.floors, self.player, self.juggernaut, self.turn)
            if contact_attack is not None:
                self._respawn_from_juggernaut(contact_attack, point, point_before_step, iris_events)
                stop_repeat = True
            elif action:
                self.message = (engine.MESSAGE_TICKS, action)
            elif construction_message:
                self.message = construction_message
        self.player.lp -= move_cost
        bridgehead_entered = False
        if not isinstance(step_result, engine._RewindRequest):
            bridgehead_entered = engine.bridgehead.recover_at_bridgehead(
                self.floors,
                self.player,
                self.floor[0],
                floor_before_step,
                point_before_step,
            )
        escape_origin = (self.floor[0], (self.player.x, self.player.y))
        if self.stage_num in d.IRIS_RATION_STAGES and engine.stage56.take_iris_ration(self.player):
            # Iris hands over a ration immediately in the later stages.
            self.player.lp = d.IRIS_RATION_LP
            stop_repeat = True
            if self.stage_num == 7:
                iris = next(m for m in self.player.members if m.role == d.MEMBER_IRIS_V2)
                message = engine.iris_v2.line("ration" if iris.rations else "rations_out")
            else:
                message = engine.trp("-- Iris.v3 gave you a ration.", 5)
            self.message = (engine.MESSAGE_TICKS, message)
        elif engine.stage56.take_iris_ration(self.player):
            self.iris_rescue_pending = True
            stop_repeat = True
            self.message = (-1, self.iris_chatter.ration_line())
            iris = next(m for m in self.player.members if m.role == d.MEMBER_IRIS)
            _emit(events, IrisRation(self.floor[0], (iris.x, iris.y)))
        elif self.stage_num == 7 and (escape := engine.stage7.emergency_escape(
            self.floors, self.player, self.floor, self.checkpoint
        )) is not None:
            stop_repeat = True
            _emit(events, Escaped(*escape_origin))
            if self.replay_context is not None:
                self.operation_path[-1] = (self.floor[0], (self.player.x, self.player.y))
            if escape == "dismissed":
                # The player is already back at the bridgehead, LP restored,
                # when the mission is called off at the end of this turn.
                self.mission_dismissed = True
            else:
                self.message = (engine.MESSAGE_TICKS, engine.iris_v2.line("escape"))
        if self.stage_num == 7 and self.bridgehead_path and self._at_bridgehead(
            (self.floor[0], (self.player.x, self.player.y))
        ):
            self._finish_expedition()
        if self.trace is not None:
            self.trace.set_turn_end_lp(self.player.lp)
            self.trace.commit_turn()
        if self.player.stage_won:
            self._finish()
            return TurnResult(
                True,
                self.message,
                stop_repeat,
                floor_before,
                self.floor[0],
                events or [],
                move,
            )
        if (
            self.stage_num == 6
            and not self.player.dungeon_core_destroyed
            and self.turn >= d.STAGE6_TURN_LIMIT
        ):
            stop_repeat = True
            self._finish()
            return TurnResult(
                True,
                self.message,
                stop_repeat,
                floor_before,
                self.floor[0],
                events or [],
                move,
            )
        if (
            self.stage_num == 6
            and not self.player.dungeon_core_destroyed
            and d.STAGE6_TURN_LIMIT - self.turn == 500
        ):
            self.message = (
                engine.MESSAGE_TICKS,
                engine.trp(
                    "-- The Dungeon Core is swelling; its rampage draws near!", 7
                ),
            )
        iris_message = self.iris_chatter.end_turn(
            self,
            iris_start,
            iris_events,
            bridgehead_entered=bridgehead_entered,
            game_spoke=self.message is not message_at_start,
        )
        if iris_message is not None:
            self.message = iris_message
        if (self.player.lp <= 0 and not self.iris_rescue_pending) or self.mission_dismissed:
            stop_repeat = True
            self._finish()
        return TurnResult(
            True, self.message, stop_repeat, floor_before, self.floor[0], events or [],
            move,
        )

    def _respawn_from_juggernaut(
        self, attack: int, contact: d.Point, previous: d.Point, events: list[GameEvent],
    ) -> None:
        assert self.juggernaut is not None
        player = self.player
        index = self.floor[0]
        current = self.floors[index]
        contact_key = (index, -1, -1)
        destination = stage9.respawn_destination(
            current, index, self.juggernaut, self.checkpoint[0],
            player.last_contact_monster == contact_key,
        )
        old_lp = player.lp
        old_item, old_source = player.item, player.item_taken_from
        party_positions = [previous, *((member.x, member.y) for member in player.members)]
        player.x, player.y = destination
        player.last_contact_monster = contact_key
        d.apply_respawn_penalty(player)
        d.clear_player_item(player)
        engine.stage56.sync_members(player, destination, (0, 0), reset=True)
        current.player_respawn_glow = destination
        events.append(Combat(index, previous, [], False, player.lp - old_lp, party_positions))
        events.append(PlayerRespawned(index, contact, destination))
        if self.replay_context is not None:
            self.operation_path[-1] = (index, destination)
        if self.trace is not None:
            self.trace.set_player(player, floor_index=index)
            self.trace.add_world_event({
                "type": "juggernaut_respawn", "attack": attack, "respawn_to": list(destination),
            })
            if old_item:
                self.trace.add_expired({"type": "item_expired", "item": old_source, "reason": "lost_on_defeat"})
        self.message = (
            engine.MESSAGE_TICKS,
            t("-- Lost to the Juggernaut (ATK {attack}) and respawned.").format(attack=attack),
        )

    def _step_stage8(
        self,
        move,
        *,
        repeat: bool = False,
        auto_repeat_stop: bool = True,
        mouse_move: bool = False,
        mouse_target=None,
        collect_events: bool = True,
    ) -> TurnResult:
        assert self.stage8 is not None
        current = self.floors[0]
        next_point = (self.player.x + move[0], self.player.y + move[1])
        if mouse_move:
            valid = stage8.in_arena(*next_point) and (
                next_point == mouse_target
                or is_route_floor(
                    current.field[next_point[1]][next_point[0]],
                    False,
                    allow_barricade=d.has_member(self.player, d.MEMBER_MASON),
                )
            )
            if not valid:
                return TurnResult(False, self.message, True, 0, 0)
        if auto_repeat_stop and repeat and (
            next_point in self.stage8.juggernaut_cells()
            or not stage8.in_arena(*next_point)
            or current.field[next_point[1]][next_point[0]] == d.CHAR_WALL
        ):
            return TurnResult(False, self.message, True, 0, 0)
        if self.message[0] == -2:
            self.message = (-1, "")
        if self.trace is not None:
            key = engine.DIR_TO_KEY.get(move)
            if key is None:
                raise RuntimeError(
                    "--trace does not support non-cardinal (e.g. diagonal joystick) movement"
                )
            self.trace.begin_turn(key)
        self.turn += 1
        outcome = self.stage8.step(current, self.player, move, self.turn)
        self.player.lp -= d.movement_lp_cost(self.player)
        if outcome.message is not None:
            self.message = outcome.message
        if self.trace is not None:
            if outcome.blocked_wall:
                self.trace.record_wall(engine.WallEvent("blocked"))
            self.trace.set_player(self.player, floor_index=0)
            if self.stage8.contained:
                self.trace.add_world_event({"type": "stage8_contained"})
            elif self.stage8.escaped:
                self.trace.add_world_event({"type": "stage8_escaped"})
            self.trace.set_turn_end_lp(self.player.lp)
            self.trace.commit_turn()
        if self.stage8.contained or self.stage8.escaped or self.player.lp <= 0:
            self._finish()
            return TurnResult(True, self.message, True, 0, 0, [], move)
        return TurnResult(True, self.message, outcome.stop_repeat, 0, 0, [], move)

    def _finish(self):
        self.phase = "game_over"
        won = self.player.stage_won
        time_up = (
            not won
            and self.stage_num == 6
            and not self.player.dungeon_core_destroyed
            and self.turn >= d.STAGE6_TURN_LIMIT
        )
        self.outcome = "win" if won else "time_up" if time_up else "lose"
        if self.trace is not None:
            self.trace.set_outcome("win" if won else "lose")
        if self.player.stage8_contained:
            self.message = (-1, engine.trp(">> The escaping lab subjects were contained! <<", 9))
        elif self.stage8 is not None and self.stage8.escaped:
            self.message = (-1, engine.trp(">> A lab subject escaped the facility! <<", 9))
        elif self.player.juggernaut_defeated:
            self.message = (-1, engine.trp(">> The Juggernaut was slain! <<", 9))
        elif self.juggernaut is not None and self.juggernaut.reached_surface:
            self.message = (-1, engine.trp(">> The Juggernaut was unleashed onto the surface! <<", 9))
        elif time_up:
            self.message = (
                -1,
                engine.trp(">> The Dungeon Core ran wild and the capital fell! <<", 9),
            )
        elif self.mission_dismissed:
            self.message = (
                -1,
                engine.trp(">> You were relieved of the Dungeon Core shard search. <<", 9),
            )
        elif won and self.player.core_shards_needed:
            self.message = (
                -1,
                engine.trp(">> All the Dungeon Core shards are collected! <<", 9),
            )
        elif not won:
            self.message = (-1, engine.trp(">> Collapsed from hunger! <<", 9))
        else:
            self.message = (-1, engine.trp(">> Treasure chest obtained! <<", 9))

    def quit_check(self):
        if self.stage8 is not None:
            return False
        cur = self._observe_world()
        return engine.quit_check(self.floors, self.player, self.floor[0], cur)

    def quit(self, *, unfinished=False):
        if self.trace is not None:
            self.trace.record_quit()
            self.trace.set_outcome("unfinished" if unfinished else "quit")
        # Quitting skips the game-over screen, unlike a finished game.
        self.phase = "quit"

    def seed_message(self):
        return engine.tr("SEED: {seed_str}").format(seed_str=self.seed_str)
