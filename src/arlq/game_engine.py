"""Shared game loop for Stages 1–6."""

import heapq
import math
from collections import Counter
from copy import deepcopy
from typing import Any, Optional, Union

from . import bridgehead, iris_v2, stage5, stage6, stage7, stage9, stage56
from . import defs as d
from . import display as ui_display
from .arlq import (
    MESSAGE_TICKS,
    PLAYER_PASSABLE_CELLS,
    GameConfig,
    activate_dungeon_core_for_defeat,
    activate_mimic_for_defeat,
    apply_barrier_damage,
    barrier_lp_damage,
    find_random_place,
    get_torched,
    iterate_ellipse_points,
    iterate_offsets,
    move_player,
    prefer_event_message,
    reveal_entities_in_fov,
    spread_caltrops,
    tick_message,
    unlock_treasure_for_defeat,
)
from .game_events import (
    BarrierHit,
    Combat,
    EntityRef,
    FloorChanged,
    GameEvent,
    Hurled,
    MemberJoined,
    PlayerRespawned,
    ShardCollected,
    WallEvent,
    _emit,
)
from .i18n import t as tr
from .i18n import trp
from .stage_replay import rewind as _rewind
from .stage_types import (
    Floor,
    ReplayContext,
    _ContactResult,
    _RewindRequest,
)
from .stage_world import (
    _has_spawn_position,
    _inside_island,
    _spawn,
    build,
    build_single_floor,
)
from .trace import DIR_TO_KEY, TraceRecorder
from .utils import bit_count, player_spawn_exclusion, rand

ELF_REPEAT_MESSAGES = {
    "K": "-- The Collector Elf (K) looks satisfied.",
    "H": "-- Keep the protective amulet close to your skin.",
    "S": "-- The Sylvan Elf replenished your fairy nectar.",
}
STATUS_POPUP_TICKS = 2
_VORTEX_HATCH_RANKS = (
    (0, 2),
    (3, 1),
)


def _set_status_popup(player: d.Player, text: str, tone: str = "default") -> None:
    player.status_popup = text
    player.status_popup_tone = tone
    player.status_popup_ticks = STATUS_POPUP_TICKS


def _format_popup_amount(amount: float) -> str:
    return f"{amount:.1f}".rstrip("0").rstrip(".")


def _find_escape_place(current: Floor, far_from: Optional[d.Point] = None) -> d.Point:
    """Find an open destination outside a sealed island room."""
    return find_random_place(
        current.entities,
        current.field,
        distance=2,
        far_from=far_from,
        avoid=lambda point: _inside_island(point, current.island),
    )


def reachable_known_cells(
    field: list[list[str]],
    seen: list[list[int]],
    visible: list[list[int]],
    entities: list[d.Entity],
    player: d.Player,
    phase_walls: Optional[set[d.Point]] = None,
    terminal_targets: Optional[set[d.Point]] = None,
    include_unexplored: bool = False,
) -> set[d.Point]:
    """Find reachable cells, optionally including unexplored terrain for exit checks."""
    height = len(field)
    width = len(field[0]) if field else 0
    if not width or not (0 <= player.x < width and 0 <= player.y < height):
        return set()

    known = [
        [int(include_unexplored or seen[y][x] or visible[y][x]) for x in range(width)]
        for y in range(height)
    ]
    blocked = {
        (entity.x, entity.y)
        for entity in entities
        if not isinstance(entity, d.Player)
        and 0 <= entity.x < width
        and 0 <= entity.y < height
        and known[entity.y][entity.x]
    }
    start = (player.x, player.y)
    distances: dict[d.Point, float] = {start: 0}
    pending: list[tuple[float, int, int]] = [(0, player.y, player.x)]
    neighbors = ((0, -1), (-1, 0), (1, 0), (0, 1))

    while pending:
        cost, y, x = heapq.heappop(pending)
        point = (x, y)
        if cost != distances[point]:
            continue
        if point != start and point in (terminal_targets or ()):
            continue
        for dx, dy in neighbors:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            if not known[ny][nx] or ((nx, ny) in blocked and (nx, ny) not in (terminal_targets or ())):
                continue

            cell = field[ny][nx]
            if cell == d.CHAR_D_GATE and not d.has_member(player, d.MEMBER_DUNGEON_EXPLORER):
                continue
            if (nx, ny) in (terminal_targets or ()):
                terrain_cost = d.movement_lp_cost(player)
            elif (nx, ny) in (phase_walls or ()) or (
                cell == d.CHAR_GOLEM_WALL and d.has_member(player, d.MEMBER_ROGUE)
            ) or (
                cell == d.CHAR_BARRICADE and d.has_member(player, d.MEMBER_MASON)
            ):
                terrain_cost = d.movement_lp_cost(player)
            elif cell in (d.CHAR_FLOOR, d.CHAR_BRIDGEHEAD, d.CHAR_D_GATE, *d.HIDDEN_STAIRS_CHARS):
                terrain_cost = d.movement_lp_cost(player)
            elif (include_unexplored and cell == d.CHAR_HIDDEN_D_GATE
                  and d.has_member(player, d.MEMBER_DUNGEON_EXPLORER)):
                terrain_cost = d.movement_lp_cost(player)
            elif cell == d.CHAR_CALTROP:
                terrain_cost = d.movement_lp_cost(player) + d.CALTROP_LP_DAMAGE
            elif cell == d.CHAR_COLLAPSE:
                terrain_cost = d.movement_lp_cost(player)
            elif cell == d.CHAR_BARRIER:
                terrain_cost = d.movement_lp_cost(player) + barrier_lp_damage(player)
            else:
                # Walls, stairs, and unknown/special terrain are not safe
                # walking cells for this estimate.
                continue

            next_cost = cost + terrain_cost
            if next_cost >= player.lp:
                continue
            next_point = (nx, ny)
            if next_cost >= distances.get(next_point, player.lp):
                continue
            distances[next_point] = next_cost
            heapq.heappush(pending, (next_cost, ny, nx))

    return set(distances)



def _move_player(
    direction: d.Point,
    current: Floor,
    player: d.Player,
    trace: Optional[TraceRecorder] = None,
) -> Optional[WallEvent]:
    """Apply one step of player movement, including sword-breaking and Pegasus jumps."""
    jump_x = player.x + direction[0] * d.PEGASUS_STEP_X
    jump_y = player.y + direction[1] * d.PEGASUS_STEP_Y
    jump_golem_wall = (
        0 <= jump_y < len(current.field)
        and 0 <= jump_x < len(current.field[jump_y])
        and current.field[jump_y][jump_x] == d.CHAR_GOLEM_WALL
    )
    passable_cells = PLAYER_PASSABLE_CELLS
    if d.has_member(player, d.MEMBER_MASON):
        passable_cells = (*passable_cells, d.CHAR_BARRICADE)
    wall_result = move_player(
        direction,
        current.field,
        player,
        passable_cells,
        break_golem_walls=d.has_member(player, d.MEMBER_ROGUE),
    )
    if wall_result is not None and wall_result.result in {
        "sword_break", "golem_wall_break"
    } or (wall_result is not None and wall_result.result == "pegasus_phase"
          and jump_golem_wall):
        current.broken_walls.add((player.x, player.y))
        current.update_outer_wall_decor()
    if trace is not None and wall_result is not None:
        trace.record_wall(wall_result)
    return wall_result


def _visible_auto_stop_entities(
    current: Floor,
    player: d.Player,
    show_all_entities: bool,
    known_types: set[str],
) -> list[d.Entity]:
    """Return entities currently represented on the player's map."""
    visible: list[d.Entity] = []
    height = len(current.field)
    width = len(current.field[0]) if current.field else 0
    player_attack = d.current_player_attack(player)
    for entity in current.entities:
        x, y = entity.x, entity.y
        if (x, y) == (player.x, player.y) or not (0 <= x < width and 0 <= y < height):
            continue
        if show_all_entities:
            glyphs = ui_display.preview_entity_glyphs(
                entity,
                reveal_disguises=True,
                known_types=known_types,
            )
        elif current.seen[y][x]:
            glyphs = ui_display.revealed_entity_glyphs(
                entity,
                known_types,
                False,
                player_attack,
                None,
            )
        else:
            glyphs = []
        if not glyphs:
            continue
        visible.append(entity)
    return visible


def should_stop_movement_repeat(
    direction: d.Point,
    current: Floor,
    player: d.Player,
    show_all_entities: bool = False,
    known_types: Optional[set[str]] = None,
    mouse_move: bool = False,
    allow_target: bool = False,
) -> bool:
    """Check visible terrain and entities before an automatic repeated step."""
    dx, dy = direction
    nx, ny = player.x + dx, player.y + dy
    height = len(current.field)
    width = len(current.field[0]) if current.field else 0
    if not (0 <= nx < width and 0 <= ny < height):
        return True

    known_cell = bool(current.seen[ny][nx]) or show_all_entities
    cell = current.field[ny][nx]
    next_position = (nx, ny)
    passable_secret = (cell == d.CHAR_D_GATE and d.has_member(player, d.MEMBER_DUNGEON_EXPLORER)) or (
        cell == d.CHAR_GOLEM_WALL and d.has_member(player, d.MEMBER_ROGUE)
    ) or (
        cell == d.CHAR_BARRICADE and d.has_member(player, d.MEMBER_MASON)
    )
    if known_cell and cell in (
        *d.WALL_CHARS,
        d.CHAR_HIDDEN_D_GATE,
        d.CHAR_D_GATE,
        d.CHAR_CALTROP,
        d.CHAR_BARRIER,
        d.CHAR_COLLAPSE,
        *d.STAIR_CHARS,
    ) and not passable_secret and not allow_target:
        return True
    if allow_target:
        return False
    if mouse_move:
        return any(
            (entity.x, entity.y) == next_position
            and ui_display.mouse_path_obstacle(
                entity, current.seen[ny][nx], known_types or set(),
                show_all_entities, show_all_entities,
            )
            for entity in current.entities
        )
    return any(
        (entity.x, entity.y) == next_position
        for entity in _visible_auto_stop_entities(
            current, player, show_all_entities, known_types or set()
        )
    )


def _stop_movement_repeat(ui: Any) -> None:
    stop_repeat = getattr(ui, "stop_movement_repeat", None)
    if stop_repeat is not None:
        stop_repeat()


def quit_check(
    floors: list[Floor], player: d.Player, floor_index: int,
    visible: list[list[int]],
) -> bool:
    """Return whether quitting requires the stuck-player confirmation."""
    active = floors[floor_index]
    targets = {
        (entity.x, entity.y) for entity in active.entities
        if isinstance(entity, (d.Monster, d.Fairy, d.PartyMember))
        and not (isinstance(entity, d.Monster)
                 and entity.tribe.char == "M" and not entity.active)
    }
    explorer = d.has_member(player, d.MEMBER_DUNGEON_EXPLORER)
    for y, row in enumerate(active.field):
        for x, cell in enumerate(row):
            if cell in (d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN, d.CHAR_COLLAPSE):
                targets.add((x, y))
            if explorer and (cell in d.SCHOLAR_STAIR_CHARS or (
                floor_index > 0 and cell == d.CHAR_FLOOR
                and floors[floor_index - 1].field[y][x] == d.CHAR_COLLAPSE
            )):
                targets.add((x, y))
    reachable = reachable_known_cells(
        active.field, active.seen, visible, active.entities, player,
        terminal_targets=targets,
        include_unexplored=True,
    )
    return not targets.intersection(reachable)


def _apply_terrain_hazards(
    current: Floor,
    player: d.Player,
    previous: d.Point,
    trace: Optional[TraceRecorder] = None,
) -> Optional[str]:
    """Apply barrier/caltrop damage for the player's current cell.

    LP damage is summarized by a short popup near the player.
    Barrier damage does not emit a status message.
    """
    field = current.field
    event_message = None
    old_lp = player.lp
    if apply_barrier_damage(field, player, previous):
        damage = max(0, old_lp - player.lp)
        tone = "green" if d.has_member(player, d.MEMBER_GUARDIAN) else "default"
        _set_status_popup(player, f"LP-{_format_popup_amount(damage)}", tone)
        if trace is not None:
            trace.record_damage("barrier")
    if field[player.y][player.x] == d.CHAR_CALTROP:
        old_lp = player.lp
        player.lp -= d.CALTROP_LP_DAMAGE
        damage = max(0, old_lp - player.lp)
        if damage:
            _set_status_popup(player, f"LP-{_format_popup_amount(damage)}", "default")
        field[player.y][player.x] = d.CHAR_FLOOR
        if trace is not None:
            trace.record_damage("caltrop")
    return event_message


def _reveal_collapse_pits(
    floors: list[Floor], floor_index: int, collapse: d.Collapse
) -> None:
    """Reveal pits around a Collapse and mark their lower-floor rocks."""
    current = floors[floor_index]
    x_center, y_center = collapse.x, collapse.y
    current.seen[y_center][x_center] = 1
    lower = floors[floor_index + 1] if floor_index + 1 < len(floors) else None
    for dx, dy in d.COLLAPSE_FOOTPRINT_OFFSETS[1:]:
        x, y = x_center + dx, y_center + dy
        if (
            0 <= y < len(current.field)
            and 0 <= x < len(current.field[y])
            and current.field[y][x] not in (*d.WALL_CHARS, *d.HIDDEN_PASSAGE_CHARS)
        ):
            current.field[y][x] = d.CHAR_COLLAPSE
            current.seen[y][x] = 1
            if lower is not None and lower.field[y][x] in (d.CHAR_FLOOR, d.CHAR_PIT_LANDING):
                lower.decor[y][x] = (
                    d.DECOR_BOSS_ROUTE_FALLEN_ROCKS
                    if lower.decor[y][x] in (d.DECOR_BOSS_ROUTE, d.DECOR_BOSS_ROUTE_FALLEN_ROCKS)
                    else d.DECOR_FALLEN_ROCKS
                )


def _ivy_attack(current: Floor, player: d.Player, trace: Optional[TraceRecorder] = None) -> bool:
    hit = False
    for entity in current.entities:
        if (isinstance(entity, d.Monster) and entity.active and entity.tribe.char == "i"
                and abs(player.x - entity.x) + abs(player.y - entity.y) == 1):
            player.lp -= d.IVY_LP_DAMAGE
            player.known_monsters.add(d.monster_type_key(entity))
            if trace is not None:
                trace.record_damage("ivy")
            hit = True
    return hit


def _marksman_shoot(
    current: Floor, player: d.Player, trace: Optional[TraceRecorder] = None
) -> bool:
    """Resolve eligible marksman shots and retain their visible arrow marks."""
    was_shot = False
    player.marksman_damage_prevented = False
    for entity in current.entities:
        if (
            not isinstance(entity, d.Monster)
            or entity.tribe.char != "k"
            or not entity.active
        ):
            continue
        if entity.marksman_cooldown > 0:
            entity.marksman_cooldown -= 1
            if entity.marksman_cooldown > 0:
                continue
        dx, dy = player.x - entity.x, player.y - entity.y
        if (dx == 0) == (dy == 0):
            continue
        distance = abs(dx or dy)
        if distance == 1:
            continue

        step_x = 0 if dx == 0 else (1 if dx > 0 else -1)
        step_y = 0 if dy == 0 else (1 if dy > 0 else -1)
        blocked = False
        for offset in range(1, distance):
            x, y = entity.x + step_x * offset, entity.y + step_y * offset
            if current.field[y][x] in (
                *d.WALL_CHARS,
                *d.STAIR_CHARS,
                d.CHAR_HIDDEN_D_GATE,
            ):
                blocked = True
                break
            if any(
                (other.x, other.y) == (x, y)
                and (
                    isinstance(other, d.Fairy)
                    or isinstance(other, d.PartyMember)
                    or isinstance(other, d.Treasure)
                    or isinstance(other, d.Monster)
                    and other.active
                )
                for other in current.entities
            ):
                blocked = True
                break
        if blocked:
            continue

        entity.marksman_shots_fired += 1
        no_damage = (
            d.has_member(player, d.MEMBER_ROGUE)
            and entity.marksman_shots_fired % 2 == 1
        )
        if no_damage:
            player.marksman_damage_prevented = True
        else:
            player.lp -= d.MARKSMAN_LP_DAMAGE
            if trace is not None:
                trace.record_damage("marksman")
        was_shot = True
        entity.marksman_cooldown = d.MARKSMAN_COOLDOWN_TURNS
        player.known_monsters.add(d.monster_type_key(entity))
        mark = ((player.x - step_x, player.y - step_y), "-" if step_x else "|")
        marks = entity.arrow_marks
        marks[:] = [existing for existing in marks if existing[0] != mark[0]]
        marks.append(mark)
        arrow_limit = d.MARKSMAN_ARROW_LIMIT
        if len(marks) > arrow_limit:
            del marks[0]
    return was_shot


def _vortex_rearrange(
    current: Floor,
    player: d.Player,
    floor_index: int,
    center: d.Point,
    floors: Optional[list[Floor]] = None,
    radius_multiplier: float = 1.0,
    scatter_members: bool = False,
) -> None:
    """Reposition entities and forget explored floor and barrier cells.

    With scatter_members (V'), the player's party members also leave the
    party and wait somewhere inside the affected area."""
    # Keep the horizontal reach while matching the FOV ellipse's proportions.
    horizontal_radius = round(d.FIELD_WIDTH * d.VORTEX_FLOOR_DIAMETER_RATIO / 2)
    radius = round(
        horizontal_radius / d.FOV_WIDTH_EXPANSION_RATIO * radius_multiplier
    )
    affected_points = set(
        iterate_ellipse_points(
            center[0], center[1], radius, d.FOV_WIDTH_EXPANSION_RATIO
        )
    )
    movable = [
        entity
        for entity in current.entities
        if (entity.x, entity.y) in affected_points
        and (
            isinstance(entity, d.Fairy)
            or isinstance(entity, d.Treasure)
            or (
                isinstance(entity, d.Monster)
                and entity.active
                and (
                    not isinstance(entity, d.Collapse)
                    and not entity.tribe.is_elf
                    and entity.tribe.char != d.CHAR_DUNGEON_CORE
                    and entity.tribe.effect != d.EFFECT_VORTEX
                )
            )
        )
    ]
    moved_monster_barrier_cells = {
        point
        for entity in movable
        if isinstance(entity, d.Monster)
        for point in stage56.barrier_cells(current, entity)
    }
    lower = (
        floors[floor_index + 1]
        if floors is not None and floor_index + 1 < len(floors)
        else None
    )
    reserved_collapse_cells = current.collapse_landings | set().union(
        *(
            d.collapse_footprint((entity.x, entity.y))
            for entity in current.entities
            if isinstance(entity, d.Collapse)
        )
    )
    scholar_stairs = set(current.scholar_up_stairs + current.scholar_down_stairs)
    reserved_collapse_cells.update(scholar_stairs)
    if lower is not None:
        reserved_collapse_cells.update(lower.collapse_landings)
    avoid = {(player.x, player.y)} | {(entity.x, entity.y) for entity in movable}
    for entity in movable:
        if isinstance(entity, d.Monster) and entity.tribe.char == "k":
            entity.arrow_marks.clear()
    current.entities[:] = [
        entity for entity in current.entities if entity not in movable
    ]

    # Clear and rebuild only barriers inside the Vortex's affected area.
    barrier_horizontal_radius = max(1.0, radius * d.FOV_WIDTH_EXPANSION_RATIO)
    vertical_radius = max(1, radius)
    for x, y in affected_points:
        if (
            current.field[y][x] == d.CHAR_BARRIER
            and (x, y) not in current.persistent_barriers
        ):
            current.field[y][x] = d.CHAR_FLOOR

    for entity in movable:
        reserved = avoid | reserved_collapse_cells | set(
            current.up_stairs + current.down_stairs
            + current.scholar_up_stairs + current.scholar_down_stairs
        )
        occupied = {(other.x, other.y) for other in current.entities}
        candidates = [
            (x, y) for x, y in sorted(affected_points)
            if 0 < x < len(current.field[0]) - 1
            and 0 < y < len(current.field) - 1
            and (x, y) not in reserved
            and not _inside_island((x, y), current.island)
            and all(cell == d.CHAR_FLOOR for cell in current.field[y][x - 1:x + 2])
            and all(abs(x - px) > 2 or abs(y - py) > 2 for px, py in occupied)
        ]
        if candidates:
            entity.x, entity.y = rand.choice(candidates)
        current.entities.append(entity)

    if scatter_members:
        _scatter_party_members(current, player, floor_index, affected_points, reserved_collapse_cells)

    occupied = {(entity.x, entity.y) for entity in current.entities}
    for current_entity in current.entities:
        if (
            isinstance(current_entity, d.Monster)
            and stage56._barrier_offsets(current_entity)
        ):
            protected = current.collapse_landings | scholar_stairs | set(current.d_gates) | set().union(
                *(
                    d.collapse_footprint((fixed.x, fixed.y))
                    for fixed in current.entities
                    if isinstance(fixed, d.Collapse)
                )
            )
            for point in stage56.barrier_cells(current, current_entity):
                x, y = point
                if (
                    point in affected_points
                    and point not in current.broken_walls
                    and point not in occupied
                    and point not in protected
                    and current.field[y][x] == d.CHAR_FLOOR
                ):
                    current.field[y][x] = d.CHAR_BARRIER

    current_monster_barrier_cells = {
        point
        for entity in current.entities
        if isinstance(entity, d.Monster)
        for point in stage56.barrier_cells(current, entity)
    }
    stage56.clear_monster_barriers(
        current, moved_monster_barrier_cells,
        affected_points | current_monster_barrier_cells,
    )

    for x, y in affected_points:
        if (
            current.field[y][x] in (d.CHAR_FLOOR, d.CHAR_BARRIER)
            and (x, y) not in current.persistent_barriers
            and current.seen[y][x]
        ):
            normalized_distance = min(
                1.0,
                math.hypot(
                    (x - center[0]) / barrier_horizontal_radius,
                    (y - center[1]) / vertical_radius,
                ),
            )
            erased_cells_per_block = (
                4 if normalized_distance <= 0.9 else 3
            )
            hatch_rank = _VORTEX_HATCH_RANKS[y % 2][x % 2]
            if hatch_rank < erased_cells_per_block:
                current.seen[y][x] = 0


def _scatter_party_members(
    current: Floor,
    player: d.Player,
    floor_index: int,
    affected_points: set[d.Point],
    reserved: set[d.Point],
) -> None:
    """Dismiss every party member to a free floor cell in the area."""
    reserved = reserved | set(
        current.up_stairs + current.down_stairs
        + current.scholar_up_stairs + current.scholar_down_stairs
    )
    for member in player.members[:]:
        occupied = {(player.x, player.y)} | {(other.x, other.y) for other in current.entities}
        candidates = [
            (x, y) for x, y in sorted(affected_points)
            if 0 < x < len(current.field[0]) - 1
            and 0 < y < len(current.field) - 1
            and current.field[y][x] == d.CHAR_FLOOR
            and (x, y) not in reserved
            and (x, y) not in occupied
            and not _inside_island((x, y), current.island)
            and not bridgehead.in_bridgehead(current, (x, y))
        ]
        if not candidates:
            continue
        player.members.remove(member)
        member.x, member.y = rand.choice(candidates)
        member.origin_floor = floor_index
        player.known_member_floors[member.role] = floor_index + 1
        current.entities.append(member)


def _clear_barricade_decor(current: Floor, points) -> None:
    """Drop the look kept for a Stage 9 barricade where a hazard replaced it."""
    for x, y in points:
        if current.decor[y][x].startswith(d.DECOR_BARRICADE_PREFIX):
            current.decor[y][x] = d.DECOR_NONE


def _defeat_monster(
    entity: d.Monster,
    current: Floor,
    player: d.Player,
    floor: list[int],
    checkpoint: list[d.Point],
    queue: Counter[tuple[int, str]],
    trace: Optional[TraceRecorder] = None,
    floors: Optional[list[Floor]] = None,
    stage_num: int = 3,
) -> None:
    """Apply the effects of successfully defeating `entity` in combat."""
    ch = entity.tribe.char
    if ch in ("w", "f"):
        other_monster_barrier_cells = {
            point
            for other in current.entities
            if other is not entity and isinstance(other, d.Monster)
            for point in stage56.barrier_cells(current, other)
        }
        stage56.clear_monster_barriers(
            current, set(stage56.barrier_cells(current, entity)),
            other_monster_barrier_cells,
        )
    elif ch == "W":
        for x, y in stage56.barrier_cells(current, entity):
            if current.field[y][x] == d.CHAR_BARRIER:
                current.persistent_barriers.add((x, y))
    if ch == "k":
        entity.arrow_marks.clear()
    if ch == "M":
        entity.met = True
        entity.active = False

    # A successful monster defeat establishes the next respawn point.
    if not entity.tribe.is_elf:
        checkpoint[0] = (player.x, player.y)
        if trace is not None:
            trace.record_checkpoint(
                "monster_defeated", (player.x, player.y), floor[0]
            )

    # Every ordinary monster replaces the current item. This is important
    # for d (Poisoned): defeating another monster with no item must clear
    # the poison and identify the new source.
    if ch != "H":
        old_item, old_source = player.item, player.item_taken_from
        d.take_monster_item(player, entity.tribe.item, ch)
        if trace is not None and old_item:
            trace.add_expired(
                {"type": "item_expired", "item": old_source, "reason": "overwritten"}
            )

    linked_entities = (
        [linked for linked_floor in floors for linked in linked_floor.entities]
        if floors is not None else current.entities
    )
    unlock_treasure_for_defeat(entity, linked_entities)
    activate_mimic_for_defeat(entity, linked_entities)
    activate_dungeon_core_for_defeat(entity, linked_entities)
    if ch == d.CHAR_DUNGEON_CORE:
        player.dungeon_core_destroyed = True
    has_linked_targets = any(
        isinstance(target, (d.Treasure, d.Monster))
        and target.boss_id is not None
        and (isinstance(target, d.Treasure) or target.tribe.char == "M")
        for target in linked_entities
    )
    is_boss = entity.boss_id is not None or not has_linked_targets
    if is_boss and entity.tribe.effect == d.EFFECT_UNLOCK_TREASURE:
        player.boss_defeated = True
    if is_boss and ch == "W":
        player.elf_stage_flags |= d.STAGE3_W_FLAG
        player.known_monsters.add(d.monster_type_key(entity))
        player.boss_defeated = True
    elif is_boss and ch == d.CHAR_FIRE_DRAKE and entity.empowered == 2:
        player.known_monsters.add(d.monster_type_key(entity))
        player.boss_defeated = True
    if ch == "K":
        player.elf_stage_flags |= d.ELF_STAGE_K_FLAG
        d.clear_player_item(player)
    if ch == "H":
        player.elf_stage_flags |= d.ELF_STAGE_H_FLAG
    if ch == "C":
        player.elf_stage_flags |= d.ELF_STAGE_C_FLAG
    d.grant_defeat_level(player, entity.tribe)
    d.apply_feed(
        player,
        entity.tribe.feed,
        d.BISON_LP_OVERCHARGE if entity.tribe.char == "B" else 0,
    )

    if entity.tribe.effect in (d.EFFECT_CALTROP_SPREAD, d.EFFECT_ROCK_SPREAD):
        protected_collapse_cells = current.collapse_landings | set().union(
            *(
                d.collapse_footprint((collapse.x, collapse.y))
                for collapse in current.entities
                if isinstance(collapse, d.Collapse)
            )
        )
        protected_collapse_cells.update(
            current.scholar_up_stairs + current.scholar_down_stairs
        )
        protected_collapse_cells.update(current.d_gates)

    if entity.tribe.effect == d.EFFECT_CALTROP_SPREAD:
        placed_caltrops = spread_caltrops(
            current.field,
            (player.x, player.y),
            current.entities,
            protected_collapse_cells,
            radius=d.CALTROP_SPREAD_RADIUS + (entity.empowered == 2),
        )
        current.persistent_barriers.difference_update(placed_caltrops)
        _clear_barricade_decor(current, placed_caltrops)
    elif entity.tribe.effect == d.EFFECT_ROCK_SPREAD:
        for x, y in iterate_offsets(
            player.x,
            player.y,
            d.ROCK_SPREAD_OFFSETS,
            except_for_entities=current.entities,
        ):
            if (x, y) not in protected_collapse_cells and current.field[y][
                x
            ] in (d.CHAR_FLOOR, d.CHAR_BARRIER, *d.WALL_CHARS, d.CHAR_CALTROP):
                current.field[y][x] = d.CHAR_GOLEM_WALL
                current.persistent_barriers.discard((x, y))
                _clear_barricade_decor(current, ((x, y),))
    elif entity.tribe.effect == d.EFFECT_VORTEX:
        _vortex_rearrange(
            current, player, floor[0], (entity.x, entity.y), floors=floors,
            scatter_members=entity.empowered == 2,
        )

    if (
        stage_num not in (5, 6, 7)
        and d.monster_level(entity) > 0
        and ch not in d.MONSTERS_EXCLUDED_FROM_RESPAWN
        and entity.tribe.effect != d.EFFECT_UNLOCK_TREASURE
    ):
        type_key = ch if stage_num in (1, 2) else d.monster_type_key(entity)
        spawn_key = (floor[0], type_key)
        queue[spawn_key] = queue.get(spawn_key, 0) + 1


def _resolve_passive_or_repeat_contact(
    hit: int,
    entity: d.Monster,
    current: Floor,
    player: d.Player,
    contact_key: tuple[int, int, int],
    trace: Optional[TraceRecorder],
) -> Optional[_ContactResult]:
    """Handle passive monsters and elves the player has already met."""
    ch = entity.tribe.char
    if entity.tribe.passive:
        entity.revealed = True
        player.known_monsters.add(d.monster_type_key(entity))
        player.last_contact_monster = contact_key
        if trace is not None:
            trace.record_contact(
                {"type": "monster", "id": ch, "outcome": "passive"}
            )
        return _ContactResult(
            trp("-- It looks powerful, but doesn't seem to intend to attack you.", 3)
        )

    if not entity.tribe.is_elf or not entity.met:
        return None

    current.entities.pop(hit)
    if trace is not None:
        trace.record_contact({"type": "monster", "id": ch, "outcome": "refused"})
    if ch == "I":
        # The sealed Isolated Elf island has no other way out (see
        # _inside_island): once the player has met "I", every further
        # visit sends them back out instead of trapping them inside.
        current.entities.append(entity)
        player.x, player.y = _find_escape_place(current)
        return _ContactResult(
            trp(
                "-- The Isolated Elf wants to be left alone, and sends you elsewhere.",
                3,
            ),
            end_turn=True,
        )
    if ch in ELF_REPEAT_MESSAGES:
        current.entities.append(entity)
        return _ContactResult(
            trp(ELF_REPEAT_MESSAGES[ch], 7 if ch == "H" else 3), end_turn=True
        )
    return _ContactResult(None, end_turn=True)


def _resolve_elf_contact(
    entity: d.Monster,
    current: Floor,
    player: d.Player,
    floor: list[int],
    queue: Counter[tuple[int, str]],
    trace: Optional[TraceRecorder],
) -> tuple[bool, Optional[str]]:
    """Apply a first-time elf's reward or refusal, if this elf is eligible."""
    ch = entity.tribe.char
    event_message = None
    if ch == "I":
        player.elf_stage_flags |= d.ELF_STAGE_I_FLAG
        if trace is not None:
            trace.record_contact({"type": "monster", "id": "I", "outcome": "granted"})
    elif ch == "J":
        player.elf_stage_flags |= d.ELF_STAGE_J_FLAG
        player.members.append(d.PartyMember(player.x, player.y, d.MEMBER_JAVELIN_ELF))
        if trace is not None:
            trace.record_contact({"type": "monster", "id": "J", "outcome": "granted"})
    elif ch == "K" and not (player.elf_stage_flags & d.ELF_STAGE_C_FLAG):
        current.entities.append(entity)
        if player.k_elf_refused:
            player.x, player.y = _find_escape_place(current)
            current.player_respawn_glow = (player.x, player.y)
            event_message = trp("-- Respawned to a random location.", 5)
        else:
            event_message = trp("-- Please bring the cursed sword (C).", 7)
            player.k_elf_refused = True
        if trace is not None:
            trace.record_contact({"type": "monster", "id": "K", "outcome": "refused"})
    elif (
        ch == "H"
        and bit_count(
            player.elf_stage_flags
            & (
                d.ELF_STAGE_I_FLAG
                | d.ELF_STAGE_J_FLAG
                | d.ELF_STAGE_K_FLAG
                | d.ELF_STAGE_L_FLAG
                | d.ELF_STAGE_S_FLAG
            )
        )
        < 2
    ):
        current.entities.append(entity)
        if player.high_elf_refused:
            player.x, player.y = _find_escape_place(current)
            event_message = trp("-- You were sent somewhere else.", 3)
        else:
            event_message = trp("-- The High Elf does not recognize you yet.", 3)
            player.high_elf_refused = True
        if trace is not None:
            trace.record_contact({"type": "monster", "id": "H", "outcome": "refused"})
    elif ch == "L":
        if player.item == d.ITEM_POISONED:
            poison_source = player.item_taken_from
            d.clear_player_item(player)
            if trace is not None and poison_source is not None:
                trace.add_expired(
                    {
                        "type": "item_expired",
                        "item": poison_source,
                        "reason": "cleansed",
                    }
                )
        old_lp_max = d.player_lp_max(player)
        player.lifebringer_lp_max = min(
            old_lp_max + d.LIFEBRINGER_LP_MAX_INCREASE,
            d.LP_MAX_LIFEBRINGER,
        )
        player.elf_stage_flags |= d.ELF_STAGE_L_FLAG
        player.lp = d.LP_OVERCHARGE_MAX
        if player.lifebringer_lp_max > old_lp_max:
            event_message = trp(
                "-- The Lifebringer Elf restored your health and increased "
                "your LP maximum!",
                7,
            )
        else:
            event_message = trp("-- The Lifebringer Elf restored your health!", 5)
        spawn_key = (floor[0], d.monster_type_key(entity))
        queue[spawn_key] = queue.get(spawn_key, 0) + 1
        if trace is not None:
            trace.record_contact({"type": "elf", "id": "L", "outcome": "granted"})
    elif ch == "S":
        if player.elf_stage_flags & d.ELF_STAGE_S_FLAG:
            event_message = trp(ELF_REPEAT_MESSAGES["S"], 3)
        else:
            player.elf_stage_flags |= d.ELF_STAGE_S_FLAG
            event_message = entity.tribe.event_message
            if event_message:
                event_message = trp(
                    event_message, entity.tribe.event_message_importance
                )
            if trace is not None:
                trace.record_contact(
                    {"type": "elf", "id": "S", "outcome": "granted"}
                )
    else:
        return False, event_message
    return True, event_message


def _resolve_monster_contact(
    hit: int,
    entity: d.Monster,
    current: Floor,
    player: d.Player,
    floor: list[int],
    checkpoint: list[d.Point],
    queue: Counter[tuple[int, str]],
    trace: Optional[TraceRecorder] = None,
    floors: Optional[list[Floor]] = None,
    stage_num: int = 3,
) -> _ContactResult:
    """Resolve contact with a monster, including early-ending elf encounters."""
    ch = entity.tribe.char
    old_level = player.level
    old_lp_max = d.player_lp_max(player)
    event_message = None
    combat_won = False
    if not entity.tribe.is_elf and not entity.tribe.passive:
        player.last_encounter_party = d.monster_variant_label(ch, entity.empowered)
    contact_key = (floor[0], entity.x, entity.y)
    if player.item == d.ITEM_SWORD_CURSED:
        player.lp -= d.CURSED_SWORD_LP_COST
    old_lp = player.lp

    early_contact = _resolve_passive_or_repeat_contact(
        hit, entity, current, player, contact_key, trace
    )
    if early_contact is not None:
        return early_contact

    if entity.tribe.is_elf:
        player.elf_stage_floors.setdefault(ch, floor[0] + 1)
        player.known_elf_floors.add(ch)

    # Stage 3 keeps the W treasure hidden until W is defeated. Other monster
    # identities, including M, are learned by species.
    was_known = d.monster_type_key(entity) in player.known_monsters
    if ch != "W" and not entity.tribe.is_elf:
        player.known_monsters.add(d.monster_type_key(entity))
    if entity.tribe.is_elf:
        entity.revealed = True
        if player.item == d.ITEM_SPORES:
            source = player.item_taken_from
            d.clear_player_item(player)
            if trace is not None and source is not None:
                trace.add_expired(
                    {
                        "type": "item_expired",
                        "item": source,
                        "reason": "cleared_on_contact",
                    }
                )
    if ch == "M" and not was_known and trace is not None:
        trace.record_contact(
            {"type": "trap", "id": d.monster_type_key(entity), "outcome": "triggered"}
        )
    current.entities.pop(hit)

    handled_elf = False
    if entity.tribe.is_elf:
        handled_elf, event_message = _resolve_elf_contact(
            entity, current, player, floor, queue, trace
        )

    if not handled_elf:
        player.karma += 1

    if not handled_elf and d.current_player_attack(player) < d.monster_level(entity):
        assert ch != "M", "A Mimic must not defeat the player."
        # Losing still identifies the monster, including W. Treasure glyphs
        # remain gated separately by their unlock state in the renderer.
        if not entity.tribe.is_elf:
            player.known_monsters.add(d.monster_type_key(entity))
            if ch == "C":
                player.known_c_floors.add(floor[0] + 1)
        # The encounter remains on the map when the player loses. Rust
        # resolves combat before removing the monster; keeping the entity
        # here prevents a failed attack from deleting it.
        current.entities.append(entity)
        # Losing twice in a row to the very same monster (no other monster
        # contact in between) means it is blocking the only way through:
        # send the player somewhere random instead of back to the
        # checkpoint, so a too-strong monster on a bridge corridor cannot
        # soft-lock the floor.
        if player.last_contact_monster == contact_key:
            player.x, player.y = _find_escape_place(current, (entity.x, entity.y))
            event_message = trp("-- Respawned to a random location.", 5)
        else:
            player.x, player.y = checkpoint[0]
            # Keep the monster that caused this respawn visible for the next
            # frame, even when the checkpoint is outside its FOV.
            current.contact_reveal = (entity.x, entity.y)
            event_message = trp("-- Respawned!", 5)
        current.player_respawn_glow = (player.x, player.y)
        if trace is not None:
            trace.record_contact(
                {
                    "type": "monster",
                    "id": d.monster_type_key(entity),
                    "outcome": "lose",
                    "respawn_to": [player.x, player.y],
                }
            )
        d.apply_respawn_penalty(player)
        old_item, old_source = player.item, player.item_taken_from
        d.clear_player_item(player)
        if trace is not None and old_item:
            trace.add_expired(
                {"type": "item_expired", "item": old_source, "reason": "lost_on_defeat"}
            )
    elif not handled_elf:
        combat_won = True
        if trace is not None:
            trace.record_contact(
                {"type": "monster", "id": d.monster_type_key(entity), "outcome": "win"}
            )
        _defeat_monster(
            entity,
            current,
            player,
            floor,
            checkpoint,
            queue,
            trace=trace,
            floors=floors,
            stage_num=stage_num,
        )
        if ch == "M":
            # Keep the defeated Mimic occupied while choosing the escape
            # destination, then remove it so it cannot be contacted again.
            current.entities.append(entity)
            player.x, player.y = _find_escape_place(current)
            current.entities.remove(entity)
        if ch == "M":
            event_message = trp(
                "-- You defeated the Mimic, but were sent somewhere else.", 5
            )
        if ch == "W" and player.treasure_collected:
            event_message = trp(">> The King's request is complete! <<", 9)
        elif ch == d.CHAR_FIRE_DRAKE and entity.empowered == 2:
            if player.treasure_collected:
                event_message = trp(">> The King's request is complete! <<", 9)
            else:
                event_message = trp(">> Strong Fire Drake (F') defeated! <<", 9)

    if entity.tribe.is_elf and ch not in ("J", "L") and entity not in current.entities:
        entity.met = True
        current.entities.append(entity)
    elif entity.tribe.is_elf and entity not in current.entities:
        entity.met = True

    player.last_contact_monster = contact_key

    if event_message is None:
        tribe_message = entity.tribe.event_message
        if tribe_message:
            event_message = trp(
                tribe_message, entity.tribe.event_message_importance
            )

    popup = None
    if handled_elf and ch == "L":
        popup = "LP FULL"
        if d.player_lp_max(player) > old_lp_max:
            popup = (
                f"LP FULL  MAX+"
                f"{_format_popup_amount(d.player_lp_max(player) - old_lp_max)}"
            )
    elif combat_won:
        if ch == "A":
            popup = f"LVL+{_format_popup_amount(player.level - old_level)}"
        elif ch in ("b", "B"):
            gained_lp = max(0, player.lp - old_lp)
            if gained_lp:
                popup = f"LP+{_format_popup_amount(gained_lp)}"
        elif ch == "c":
            popup = "SWORD x1.5"
        elif ch == "C":
            popup = "CURSED x3"
        elif ch == "e":
            lost_lp = max(0, old_lp - player.lp)
            if lost_lp:
                popup = f"LP-{_format_popup_amount(lost_lp)}"
        elif ch == "E":
            lost_level = max(0, old_level - player.level)
            if lost_level:
                popup = f"LVL-{_format_popup_amount(lost_level)}"
    if popup:
        _set_status_popup(player, popup)

    return _ContactResult(event_message)


def _resolve_party_contact(
    entity: d.Monster,
    current: Floor,
    floors: list[Floor],
    player: d.Player,
    floor: list[int],
    checkpoint: list[d.Point],
    queue: Counter,
    trace: Optional[TraceRecorder],
    stage_num: int,
) -> _ContactResult:
    party = stage56.monster_party(current, entity, stage9_parties=stage_num == 9)
    enemy_party = [monster for monster in party if not monster.tribe.is_elf]
    composition = "".join(
        d.monster_variant_label(monster.tribe.char, monster.empowered)
        for monster in sorted(enemy_party, key=lambda monster: (monster.y, monster.x))
    )
    if composition:
        player.last_encounter_party = composition
    player.karma += 1
    strength = sum(d.monster_level(monster) for monster in party)
    contact_key = (floor[0], *min((monster.x, monster.y) for monster in party))
    boss = next(
        (monster for monster in party if monster.tribe.char in ("F", "W")), None
    )
    for monster in party:
        player.known_monsters.add(d.monster_type_key(monster))
    if player.item == d.ITEM_SWORD_CURSED:
        player.lp -= d.CURSED_SWORD_LP_COST
    won = d.current_player_attack(player) >= strength
    if trace is not None:
        for monster in party:
            trace.record_contact(
                {
                    "type": "monster",
                    "id": d.monster_type_key(monster),
                    "outcome": "win" if won else "lose",
                }
            )
    if not won:
        if player.last_contact_monster == contact_key:
            player.x, player.y = _find_escape_place(current, (entity.x, entity.y))
        else:
            player.x, player.y = checkpoint[0]
        current.contact_reveal = (entity.x, entity.y)
        current.player_respawn_glow = (player.x, player.y)
        d.apply_respawn_penalty(player)
        d.clear_player_item(player)
        player.last_contact_monster = contact_key
        return _ContactResult(trp("-- Your party lost and respawned together.", 5))

    old_level, old_lp = player.level, player.lp
    base_experience = sum(monster.tribe.experience for monster in party)
    experience = base_experience * d.experience_multiplier(player)
    feed = max(monster.tribe.feed for monster in party)
    lp_overcharge = (
        d.BISON_LP_OVERCHARGE
        if any(monster.tribe.char == "B" for monster in party)
        else 0
    )
    # Resolve ordinary drops first and swords last, so another party member's
    # item cannot immediately overwrite a sword. Remove all before V acts.
    party.sort(key=lambda monster: (
        stage56.special_monster(monster),
        monster.tribe.char in ("c", "C"),
        monster.tribe.char == "C",
    ))
    for monster in party:
        current.entities.remove(monster)
    for monster in party:
        _defeat_monster(
            monster,
            current,
            player,
            floor,
            checkpoint,
            queue,
            trace=trace,
            floors=floors,
            stage_num=stage_num,
        )
    player.level = old_level + experience
    if any(monster.tribe.effect == d.EFFECT_LEVEL_REDUCE for monster in party):
        player.level = max(1, math.floor(player.level * 2 / 3))
    jester_departed = player.level >= d.JESTER_DEPARTURE_LEVEL and d.has_member(
        player, d.MEMBER_JESTER
    )
    if jester_departed:
        jester = next(member for member in player.members if member.role == d.MEMBER_JESTER)
        player.members[:] = [member for member in player.members
                             if member.role != d.MEMBER_JESTER]
        # It stays on this floor, where the player sees it leave.
        player.known_member_floors[d.MEMBER_JESTER] = floor[0] + 1
        available = [point for point in stage56._open_points(current)
                     if point != (player.x, player.y)]
        if available:
            jester.x, jester.y = min(
                available, key=lambda point: abs(point[0] - jester.x) + abs(point[1] - jester.y)
            )
            jester.origin_floor = floor[0]
            current.entities.append(jester)
    player.lp = old_lp
    d.apply_feed(player, feed, lp_overcharge)
    if any(monster.tribe.char == "M" for monster in party):
        player.x, player.y = _find_escape_place(current)
    player.last_contact_monster = contact_key
    party_chars = {monster.tribe.char for monster in party}
    boss_message = None
    if boss is not None and boss.tribe.event_message:
        message = boss.tribe.event_message
        if (
            stage_num == 6
            and boss.tribe.char == d.CHAR_FIRE_DRAKE
            and boss.empowered == 2
        ):
            message = "-- The Dungeon Core has appeared!"
        boss_message = trp(message, boss.tribe.event_message_importance)
    if stage_num == 6 and d.CHAR_DUNGEON_CORE in party_chars:
        boss_message = trp("-- The Dungeon Core is destroyed! The capital is saved.", 9)
    popup = None
    popup_tone = "default"
    if "A" in party_chars and player.level > old_level:
        popup = f"LVL+{_format_popup_amount(player.level - old_level)}"
        if d.experience_multiplier(player) != 1:
            popup_tone = "green"
    elif "E" in party_chars:
        lost_level = max(0, old_level - player.level)
        if lost_level:
            popup = f"LVL-{_format_popup_amount(lost_level)}"
    elif "b" in party_chars or "B" in party_chars:
        gained_lp = max(0, player.lp - old_lp)
        if gained_lp:
            popup = f"LP+{_format_popup_amount(gained_lp)}"
    elif "C" in party_chars:
        popup = "CURSED x3"
    elif "c" in party_chars:
        popup = "SWORD x1.5"
    elif "e" in party_chars:
        lost_lp = max(0, old_lp - player.lp)
        if lost_lp:
            popup = f"LP-{_format_popup_amount(lost_lp)}"
    if popup:
        _set_status_popup(player, popup, popup_tone)
    return _ContactResult(boss_message or (
        trp("-- Jester left the party.", 5) if jester_departed else None
    ))


def _resolve_contact(
    hit: int,
    current: Floor,
    floors: list[Floor],
    player: d.Player,
    floor: list[int],
    checkpoint: list[d.Point],
    queue: Counter[tuple[int, str]],
    trace: Optional[TraceRecorder] = None,
    stage_num: int = 3,
) -> _ContactResult:
    """Resolve contact with the entity at `hit` in current.entities.

    The result explicitly marks encounters that end the turn immediately,
    bypassing the usual end-of-turn processing (Loop Fairy rewind and
    repeated elf contact).
    """
    entity = current.entities[hit]

    if isinstance(entity, d.PartyMember):
        wounded_knight = stage_num == 9 and entity.role == d.MEMBER_KNIGHT
        if wounded_knight and not d.has_member(player, d.MEMBER_IRIS_V3):
            return _ContactResult(trp("-- The wounded Knight needs Iris.v3's potion.", 5))
        if (entity.role == d.MEMBER_JESTER
                and player.level >= d.JESTER_DEPARTURE_LEVEL):
            if trace is not None:
                trace.record_contact({"type": "member", "id": entity.role, "joined": False})
            return _ContactResult(trp("-- Jester cannot join your party.", 5))
        party_limit = None if stage_num == 9 else d.PARTY_LIMIT
        # A member pushed out of a full party goes back near the bridgehead,
        # to be met again; in the Stage 5 tutorial it is gone.
        departed = (player.members[1] if stage_num != 5 and party_limit is not None
                    and len(player.members) == party_limit else None)
        rejoined = entity.role in player.joined_members
        result = stage56.recruit(current, player, entity, party_limit=party_limit)
        if stage_num == 9:
            player.members.sort(key=lambda member: member.role == d.MEMBER_MASON)
        if wounded_knight:
            result = trp("-- Iris.v3 healed the Knight, and the Knight joined you.", 5)
        if entity.role == d.MEMBER_IRIS_V2:
            result = iris_v2.line("rejoin" if rejoined else "join")
        if departed is not None:
            stage6.relocate_candidates(floors, player, [departed], floor[0])
        if trace is not None:
            trace.record_contact({"type": "member", "id": entity.role,
                                  "joined": entity in player.members})
        return _ContactResult(result)

    if isinstance(entity, d.CoreShard):
        if trace is not None:
            trace.record_contact({"type": "core_shard", "collected": True})
        return _ContactResult(stage7.collect_core_shard(current, player, entity))

    if isinstance(entity, d.Treasure):
        collected = entity.unlocked
        if trace is not None:
            trace.record_contact(
                {"type": "treasure", "id": entity.unlock_key, "collected": collected}
            )
        if collected:
            current.entities.pop(hit)
            player.treasure_collected = True
            if not player.boss_defeated:
                return _ContactResult(
                    trp(
                        "-- You took the treasure chest, but the King's request remains.",
                        7,
                    )
                )
        return _ContactResult(None)

    if isinstance(entity, d.Fairy):
        ch = entity.tribe.char
        if trace is not None:
            trace.record_contact({"type": "companion", "id": ch})
        # The game loop handles rewind after this step returns its request.
        if ch == "l":
            entity.revealed = True
            return _ContactResult(
                None, end_turn=True, message_ticks=5, rewind_requested=True
            )
        entity.revealed = True
        current.entities.pop(hit)
        if (
            ch != "l"
            and player.elf_stage_flags & d.ELF_STAGE_S_FLAG
        ):
            entity.durability = math.ceil(
                entity.tribe.durability * d.SYLVAN_FAIRY_DURATION_MULTIPLIER
            )
        player.fairy = entity
        player.karma = 0
        tribe_message = entity.tribe.event_message
        return _ContactResult(
            trp(tribe_message, entity.tribe.event_message_importance)
            if tribe_message
            else None
        )

    assert isinstance(entity, d.Monster)
    if not entity.active:
        return _ContactResult(None)
    if stage_num in d.PARTY_STAGES:
        return _resolve_party_contact(
            entity, current, floors, player, floor, checkpoint, queue, trace, stage_num,
        )
    return _resolve_monster_contact(
        hit,
        entity,
        current,
        player,
        floor,
        checkpoint,
        queue,
        trace=trace,
        floors=floors,
        stage_num=stage_num,
    )


def _handle_floor_transition(
    current: Floor,
    floors: list[Floor],
    player: d.Player,
    floor: list[int],
    checkpoint: list[d.Point],
) -> Optional[str]:
    point = (player.x, player.y)
    if (
        floor[0] > 0
        and current.field[player.y][player.x] in (d.CHAR_PIT_LANDING, d.CHAR_SCHOLAR_STAIRS_UP)
        and floors[floor[0] - 1].field[player.y][player.x] == d.CHAR_COLLAPSE
    ):
        if not d.has_member(player, d.MEMBER_DUNGEON_EXPLORER):
            return None
        floor[0] -= 1
        player.just_climbed_pit = True
        checkpoint[0] = point
        return trp("-- Ascended to floor {n}/{total}.", 1).format(
            n=floor[0] + 1, total=len(floors)
        )
    legacy_floors = not any(
        f.up_stairs or f.down_stairs or f.scholar_up_stairs or f.scholar_down_stairs
        for f in floors
    )
    down_stairs = list(
        current.down_stairs or ([current.down] if legacy_floors else [])
    )
    up_stairs = list(current.up_stairs or ([current.up] if legacy_floors else []))
    down_stairs += [
        point for point in current.scholar_down_stairs
        if current.field[point[1]][point[0]] == d.CHAR_SCHOLAR_STAIRS_DOWN
    ]
    up_stairs += [
        point for point in current.scholar_up_stairs
        if current.field[point[1]][point[0]] == d.CHAR_SCHOLAR_STAIRS_UP
    ]
    floor_count = len(floors)
    if floor[0] < floor_count - 1 and point in down_stairs:
        stair_index = down_stairs.index(point)
        secret_stair_index = (
            current.scholar_down_stairs.index(point)
            if point in current.scholar_down_stairs
            else None
        )
        floor[0] += 1
        destination_floor = floors[floor[0]]
        destination_stairs = list(
            destination_floor.up_stairs or [destination_floor.up]
        )
        destination_stairs += destination_floor.scholar_up_stairs
        player.x, player.y = destination_stairs[
            min(stair_index, len(destination_stairs) - 1)
        ]
        if secret_stair_index is not None:
            x, y = destination_floor.scholar_up_stairs[secret_stair_index]
            destination_floor.field[y][x] = d.CHAR_SCHOLAR_STAIRS_UP
            destination_floor.seen[y][x] = 1
        checkpoint[0] = (player.x, player.y)
        return trp("-- Descended to floor {n}/{total}.", 1).format(
            n=floor[0] + 1, total=floor_count
        )
    if floor[0] > 0 and point in up_stairs:
        stair_index = up_stairs.index(point)
        secret_stair_index = (
            current.scholar_up_stairs.index(point)
            if point in current.scholar_up_stairs
            else None
        )
        floor[0] -= 1
        destination_floor = floors[floor[0]]
        destination_stairs = list(
            destination_floor.down_stairs or [destination_floor.down]
        )
        destination_stairs += destination_floor.scholar_down_stairs
        player.x, player.y = destination_stairs[
            min(stair_index, len(destination_stairs) - 1)
        ]
        if secret_stair_index is not None:
            x, y = destination_floor.scholar_down_stairs[secret_stair_index]
            destination_floor.field[y][x] = d.CHAR_SCHOLAR_STAIRS_DOWN
            destination_floor.seen[y][x] = 1
        checkpoint[0] = (player.x, player.y)
        return trp("-- Ascended to floor {n}/{total}.", 1).format(
            n=floor[0] + 1, total=floor_count
        )
    return None


def _reveal_paired_stair_cells(floors: list[Floor]) -> None:
    """Mark a stair's matching cell on the adjacent floor as known."""
    for index in range(len(floors) - 1):
        upper = floors[index]
        lower = floors[index + 1]
        down_stairs = upper.down_stairs or [upper.down]
        up_stairs = lower.up_stairs or [lower.up]
        for stair_index, upper_point in enumerate(down_stairs):
            lower_point = up_stairs[min(stair_index, len(up_stairs) - 1)]
            ux, uy = upper_point
            lx, ly = lower_point
            if upper.seen[uy][ux] or lower.seen[ly][lx]:
                upper.seen[uy][ux] = 1
                lower.seen[ly][lx] = 1


def _process_respawn_queue(
    floors: list[Floor],
    player: d.Player,
    floor: list[int],
    queue: Counter[tuple[int, str]],
    turn: int,
    trace: Optional[TraceRecorder] = None,
    stage_num: int = 0,
    juggernaut: Optional[stage9.Juggernaut] = None,
) -> None:
    if turn % d.MONSTER_RESPAWN_INTERVAL != 0:
        return
    for (queued_floor, type_key), count in list(queue.items()):
        if not count:
            continue
        ch = type_key[:-1] if type_key[-1].isdigit() else type_key
        if (stage_num == 6 and ch in ("l", "n", "o", "p")
                and ch not in floors[queued_floor].stage6_fairy_chars):
            continue
        if ch == "k" and turn % d.MARKSMAN_RESPAWN_INTERVAL:
            continue
        tribe = d.CHAR_TO_TRIBE[ch]
        spawn_floor = (
            rand.randrange(len(floors))
            if isinstance(tribe, d.MonsterTribe) and tribe.respawn_on_random_floor
            else queued_floor
        )
        is_monster = isinstance(tribe, d.MonsterTribe) and not isinstance(tribe, d.ElfTribe)
        avoid = (
            player_spawn_exclusion((player.x, player.y)) if is_monster
            else {(player.x, player.y)}
        ) if spawn_floor == floor[0] else set()
        avoid.update(floors[spawn_floor].collapse_landings)
        if floors[spawn_floor].bridgehead is not None:
            bx, by = floors[spawn_floor].bridgehead
            avoid.update(((bx, by), (bx + 1, by)))
        if stage_num == 9 and juggernaut is not None:
            avoid.update(point for point, _ in stage9.glyphs(juggernaut, spawn_floor))
        if type_key[-1].isdigit():
            ch = type_key[:-1]
            empowered = int(type_key[-1])
        else:
            ch = type_key
            empowered = 1
        args = (
            floors[spawn_floor].entities,
            floors[spawn_floor].field,
            ch,
            avoid,
            floors[spawn_floor].island,
            spawn_floor,
        )
        previous_entity_count = len(floors[spawn_floor].entities)
        respawned = None
        if stage_num == 6:
            point = stage56.respawn(
                floors[spawn_floor], ch, empowered, spawn_floor, avoid,
                floor_index=spawn_floor,
            )
            if point is None:
                continue
            x, y = point
        elif stage_num == 9 and is_monster:
            point = stage9.spawn_monster(floors[spawn_floor], spawn_floor, ch, empowered, avoid)
            if point is None:
                continue
            x, y = point
        elif is_monster and not _has_spawn_position(
            floors[spawn_floor].entities, floors[spawn_floor].field,
            avoid, floors[spawn_floor].island,
        ):
            continue
        elif empowered == 1:
            x, y = _spawn(*args)
        else:
            x, y = _spawn(*args, empowered)
        if len(floors[spawn_floor].entities) > previous_entity_count:
            respawned = floors[spawn_floor].entities[-1]
            # Fairies and elves come back as a move, not a respawn: no light.
            if isinstance(respawned, d.Monster) and not isinstance(respawned, d.Elf):
                floors[spawn_floor].respawn_glows[respawned.x, respawned.y] = (
                    d.RESPAWN_GLOW_TURNS
                )
            if isinstance(respawned, d.Fairy):
                respawned.revealed = True
            elif isinstance(respawned, d.Elf):
                if respawned.tribe.char == "L":
                    # Lifebringer grants its LP restoration on every contact,
                    # so a respawned L must be treated as not yet met.
                    respawned.met = False
                    respawned.revealed = True
                else:
                    respawned.met = True
        queue[(queued_floor, type_key)] -= 1
        if trace is not None:
            if isinstance(respawned, d.Elf):
                kind = "elf"
            elif isinstance(respawned, d.Monster):
                kind = "monster"
            else:
                kind = "companion"
            trace.add_world_event(
                {
                    "type": "respawn",
                    "kind": kind,
                    "id": type_key,
                    "at": [x, y],
                    "floor": spawn_floor,
                }
            )


def _scatter_waiting_members(
    stage_num: int, floors: list[Floor], player: d.Player, from_floor: int,
    from_point: d.Point, to_floor: int,
) -> None:
    """Members waiting to be met move when the player changes floors, on
    every stage with them but two: the Stage 5 tutorial places them by hand,
    and Stage 9's wounded Knights stay where they fell."""
    if stage_num not in d.PARTY_STAGES or stage_num in (5, 9):
        return
    stage6.scatter_members_on_new_route(
        floors, player, from_floor, from_point, to_floor, stage_num=stage_num,
    )


def _on_juggernaut(
    juggernaut: Optional[stage9.Juggernaut], floor_index: int, point: d.Point,
) -> bool:
    return juggernaut is not None and any(
        point == cell for cell, _ in stage9.glyphs(juggernaut, floor_index)
    )


def _process_multi_floor_turn(
    direction: d.Point,
    floors: list[Floor],
    player: d.Player,
    floor: list[int],
    checkpoint: list[d.Point],
    queue: Counter[tuple[int, str]],
    turn: int,
    stage_num: int = 3,
    trace: Optional[TraceRecorder] = None,
    repeat_stop_reasons: Optional[set[str]] = None,
    events: Optional[list[GameEvent]] = None,
    # GameSession always passes this. Direct callers that omit it skip the
    # discovery update after barrier damage, unlike real play.
    torch_radius: Optional[int] = None,
    mouse_move: bool = False,
    juggernaut: Optional[stage9.Juggernaut] = None,
) -> Union[tuple[int, str], _RewindRequest, None]:
    if player.status_popup_ticks > 0:
        player.status_popup_ticks -= 1
        if player.status_popup_ticks == 0:
            player.status_popup = None
    for each_floor in floors:
        each_floor.player_respawn_glow = None
        each_floor.respawn_glows = {
            pos: turns - 1 for pos, turns in each_floor.respawn_glows.items() if turns > 1
        }
    current = floors[floor[0]]

    previous = (player.x, player.y)
    initial_floor = floor[0]
    just_climbed_pit = player.just_climbed_pit
    player.just_climbed_pit = False
    standing_on_collapse = (
        current.field[previous[1]][previous[0]] == d.CHAR_COLLAPSE
        and not just_climbed_pit
    )
    wall_result = None
    if not standing_on_collapse:
        wall_result = _move_player(direction, current, player, trace=trace)
    # A wall broken on a floor seam (by sword, Rogue, or a Pegasus landing on
    # a Golem wall) opens as the shared stair. open_seam ignores other cells.
    if (stage_num in d.SEAM_STAGES and wall_result is not None
            and wall_result.result in ("sword_break", "golem_wall_break",
                                       "pegasus_phase")):
        stage7.open_seam(floors, floor[0], (player.x, player.y))
    crossing_seam = (
        stage_num in d.SEAM_STAGES and wall_result is not None
        and wall_result.result == "blocked"
        and stage7.pushes_across_seam(current, previous, direction)
    )
    if (wall_result is not None and repeat_stop_reasons is not None
            and not (mouse_move and wall_result.result == "golem_wall_break")):
        repeat_stop_reasons.add("wall_interaction")
    if standing_on_collapse and repeat_stop_reasons is not None:
        repeat_stop_reasons.add("collapse_transition")

    collapse_contact = next(
        (
            entity
            for entity in current.entities
            if isinstance(entity, d.Collapse)
            and (entity.x, entity.y) == (player.x, player.y)
        ),
        None,
    )
    if (
        not standing_on_collapse
        and collapse_contact is not None
        and previous != (collapse_contact.x, collapse_contact.y)
    ):
        if repeat_stop_reasons is not None:
            repeat_stop_reasons.add("collapse_triggered")
        _reveal_collapse_pits(floors, floor[0], collapse_contact)

    entered_pit = (
        not standing_on_collapse
        and (player.x, player.y) != previous
        and current.field[player.y][player.x] == d.CHAR_COLLAPSE
    )
    if entered_pit and repeat_stop_reasons is not None:
        repeat_stop_reasons.add("collapse_transition")

    movement_destination = (player.x, player.y)
    checkpoint_x, checkpoint_y = checkpoint[0]
    if (
        movement_destination != previous
        and current.field[checkpoint_y][checkpoint_x] == d.CHAR_COLLAPSE
        and current.field[player.y][player.x] != d.CHAR_COLLAPSE
    ):
        checkpoint[0] = movement_destination
        if trace is not None:
            trace.record_checkpoint("left_pit", movement_destination, floor[0])

    # l contact is a control-flow event, not an ordinary gameplay turn. Detect
    # it before terrain hazards, monster actions, follower movement, stairs,
    # and respawn processing can mutate the state.
    hit = next(
        (
            i
            for i, entity in enumerate(current.entities)
            if (entity.x, entity.y) == (player.x, player.y)
        ),
        None,
    )
    if hit is not None and not standing_on_collapse:
        entity = current.entities[hit]
        if isinstance(entity, d.Fairy) and entity.tribe.char == "l":
            contact = _resolve_contact(
                hit,
                current,
                floors,
                player,
                floor,
                checkpoint,
                queue,
                trace=trace,
                stage_num=stage_num,
            )
            if contact.rewind_requested:
                return _RewindRequest(floor[0])

    event_message: Optional[str] = None
    collapse_transition = False

    def _fall_into_collapse(collapse_point: d.Point, *, record_trap_contact: bool) -> None:
        nonlocal current, event_message, collapse_transition
        collapse_hit = next(
            (
                entity
                for entity in current.entities
                if isinstance(entity, d.Collapse)
                and collapse_point in d.collapse_footprint((entity.x, entity.y))
            ),
            None,
        )
        from_floor = floor[0]
        if collapse_hit is not None:
            current.seen[collapse_hit.y][collapse_hit.x] = 1
        current.seen[collapse_point[1]][collapse_point[0]] = 1
        floor[0] += 1
        checkpoint[0] = (player.x, player.y)
        if trace is not None:
            trace.record_checkpoint("trap_fall", (player.x, player.y), floor[0])
            if record_trap_contact:
                trace.record_contact(
                    {
                        "type": "trap",
                        "id": d.CHAR_COLLAPSE,
                        "outcome": "fallen",
                        "from_floor": from_floor,
                        "to_floor": floor[0],
                        "at": [player.x, player.y],
                    }
                )
        event_message = trp(
            "-- The floor gives way! You fall to floor {n}/{total}.", 5
        ).format(n=floor[0] + 1, total=len(floors))
        current = floors[floor[0]]
        collapse_transition = True
        _emit(events, FloorChanged(from_floor, "fall", floor[0], collapse_point))
        _scatter_waiting_members(stage_num, floors, player, from_floor, collapse_point, floor[0])
        if stage_num in d.IRIS_RATION_STAGES:
            stage7.return_waiting_iris(floors, player, floor[0])

    if standing_on_collapse or entered_pit:
        _fall_into_collapse(
            previous if standing_on_collapse else (player.x, player.y),
            record_trap_contact=True,
        )
    # Stepping into a Hurlhorn too strong to defeat throws the player on past
    # it instead of a respawn: 1 LP and the move, nothing else. The rest of
    # the turn then runs at the landing cell.
    hurl_damage = 0.0
    throw = None
    if (not (standing_on_collapse or collapse_transition)
            and not _on_juggernaut(juggernaut, floor[0], (player.x, player.y))):
        extra_blockers = (
            (cell for cell, _ in stage9.glyphs(juggernaut, floor[0]))
            if juggernaut is not None else ()
        )
        throw = stage7.hurlhorn_throw(current, player, previous, extra_blockers)
    if throw is not None:
        hurlhorn, path = throw
        player.x, player.y = path[-1] if path else previous
        if path:
            _emit(events, Hurled(floor[0], previous, path[-1]))
        hurl_lp = player.lp
        player.lp -= d.HURLHORN_LP_DAMAGE
        hurl_damage = hurl_lp - player.lp
        hurlhorn_key = d.monster_type_key(hurlhorn)
        player.known_monsters.add(hurlhorn_key)
        player.last_encounter_party = d.monster_variant_label("h", hurlhorn.empowered)
        player.last_contact_monster = (floor[0], hurlhorn.x, hurlhorn.y)
        if trace is not None:
            trace.record_contact({"type": "monster", "id": hurlhorn_key,
                                  "outcome": "hurled", "to": [player.x, player.y]})
            trace.record_damage("hurlhorn")
        if repeat_stop_reasons is not None:
            repeat_stop_reasons.add("hurled")
        if path:
            landed_collapse = next(
                (
                    entity
                    for entity in current.entities
                    if isinstance(entity, d.Collapse)
                    and (entity.x, entity.y) == (player.x, player.y)
                ),
                None,
            )
            if landed_collapse is not None:
                if repeat_stop_reasons is not None:
                    repeat_stop_reasons.add("collapse_triggered")
                _reveal_collapse_pits(floors, floor[0], landed_collapse)
            if (
                current.field[player.y][player.x] == d.CHAR_COLLAPSE
                and floor[0] + 1 < len(floors)
            ):
                if repeat_stop_reasons is not None:
                    repeat_stop_reasons.add("collapse_transition")
                _fall_into_collapse((player.x, player.y), record_trap_contact=False)
    guardian_reduced_hazard = d.has_member(player, d.MEMBER_GUARDIAN) and (
        current.field[player.y][player.x] == d.CHAR_BARRIER
    )
    old_hazard_lp = player.lp
    on_caltrop = current.field[player.y][player.x] == d.CHAR_CALTROP
    hazard_message = _apply_terrain_hazards(
        current, player, previous, trace=trace
    )
    if stage_num in d.SEAM_STAGES and on_caltrop:
        # A cleared caltrop on a floor seam reopens as the shared stair.
        stage7.open_seam(floors, floor[0], (player.x, player.y))
    if hazard_message is not None:
        event_message = hazard_message
    if (player.lp < old_hazard_lp
            and current.field[player.y][player.x] == d.CHAR_BARRIER):
        _emit(
            events,
            BarrierHit(floor[0], (player.x, player.y), old_hazard_lp - player.lp),
        )
        # Gameplay rule: barrier damage settles the view at the barrier
        # before marksman, ivy, and contact resolution. This is not a
        # leftover of the removed barrier redraw; traces depend on it.
        if torch_radius is not None:
            observe_world(floors, player, floor[0], torch_radius)
    player.marksman_damage_prevented = False
    if (player.x, player.y) != previous or collapse_transition:
        marksman_hit = _marksman_shoot(current, player, trace)
        if marksman_hit and repeat_stop_reasons is not None:
            repeat_stop_reasons.add("marksman_hit")
    if _ivy_attack(current, player, trace):
        if repeat_stop_reasons is not None:
            repeat_stop_reasons.add("ivy_hit")
    hazard_damage = max(0, old_hazard_lp - player.lp) + hurl_damage
    if mouse_move and hazard_damage and repeat_stop_reasons is not None:
        repeat_stop_reasons.add("damage")
    if hazard_damage or player.marksman_damage_prevented:
        tone = (
            "green"
            if guardian_reduced_hazard or player.marksman_damage_prevented
            else "default"
        )
        _set_status_popup(player, f"LP-{_format_popup_amount(hazard_damage)}", tone)

    hit = next(
        (
            i
            for i, entity in enumerate(current.entities)
            if (entity.x, entity.y) == (player.x, player.y)
        ),
        None,
    )
    if hit is not None:
        entity = current.entities[hit]
        if (isinstance(entity, d.Monster) and not entity.tribe.is_elf
                and _on_juggernaut(juggernaut, floor[0], (player.x, player.y))):
            hit = None
    if hit is not None:
        entity = current.entities[hit]
        combat_event = None
        contact_lp = player.lp
        boss_was_defeated = player.boss_defeated
        core_was_destroyed = player.dungeon_core_destroyed
        boss_point = core_point = None
        if (events is not None
                and isinstance(entity, d.Monster) and entity.active
                and not entity.tribe.is_elf
                and not entity.tribe.passive
                and (entity.tribe.char != "M" or entity.active)):
            enemies = (stage56.monster_party(current, entity, stage9_parties=stage_num == 9)
                       if stage_num in d.PARTY_STAGES else [entity])
            won = d.current_player_attack(player) >= sum(
                d.monster_level(monster) for monster in enemies
            )
            core_point = next(
                ((monster.x, monster.y) for monster in enemies
                 if monster.tribe.char == d.CHAR_DUNGEON_CORE),
                None,
            )
            if core_point is None:
                boss_point = next(
                    ((monster.x, monster.y) for monster in enemies
                     if monster.boss_id is not None),
                    (entity.x, entity.y),
                )
            combat_event = Combat(
                floor[0],
                previous,
                [
                    (EntityRef(monster.uid, monster.tribe.char, "monster"),
                     (monster.x, monster.y))
                    for monster in enemies
                ],
                won,
                0,
                [previous, *((member.x, member.y) for member in player.members)],
            )
            _emit(events, combat_event)
        if isinstance(entity, d.CoreShard):
            _emit(events, ShardCollected(floor[0], (entity.x, entity.y), entity.uid))
        met_at = (entity.x, entity.y)
        contact_origin = (player.x, player.y)
        contact = _resolve_contact(
            hit,
            current,
            floors,
            player,
            floor,
            checkpoint,
            queue,
            trace=trace,
            stage_num=stage_num,
        )
        if stage_num == 7 and current.player_respawn_glow is not None:
            _emit(events, PlayerRespawned(floor[0], contact_origin, (player.x, player.y)))
        if isinstance(entity, d.PartyMember) and any(member is entity for member in player.members):
            _emit(events, MemberJoined(floor[0], met_at, entity.role))
        if mouse_move and player.lp < contact_lp and repeat_stop_reasons is not None:
            repeat_stop_reasons.add("damage")
        if combat_event is not None:
            combat_event.lp_delta = player.lp - contact_lp
            if (combat_event.won and not boss_was_defeated
                    and player.boss_defeated):
                combat_event.boss_at = boss_point
            if (combat_event.won and not core_was_destroyed
                    and player.dungeon_core_destroyed):
                combat_event.core_at = core_point
        if contact.end_turn:
            end_turn_message = prefer_event_message(event_message, contact.message)
            return (
                (contact.message_ticks, end_turn_message)
                if end_turn_message
                else None
            )
        event_message = prefer_event_message(event_message, contact.message)

    if (
        player.fairy is not None
        and player.karma >= player.fairy.durability
    ):
        ch = player.fairy.tribe.char
        # Respawn on the floor the fairy came from, not wherever it was
        # carried to and expired: otherwise a floor that never lost its own
        # copy can end up with two once the queued respawn fires.
        origin_floor = player.fairy.origin_floor
        if origin_floor is None:
            origin_floor = floor[0]
        spawn_key = (origin_floor, ch)
        queue[spawn_key] = queue.get(spawn_key, 0) + 1
        player.fairy = None
        event_message = prefer_event_message(
            event_message, trp("-- The fairy vanishes.", 3)
        )
        if trace is not None:
            trace.add_expired({"type": "companion_departed", "id": ch})

    reveal_entities_in_fov(player, current.entities, floor_index=floor[0])

    floor_before = floor[0]
    transition_message = (
        None
        if (
            collapse_transition
            or (player.x, player.y) != movement_destination
            or (movement_destination == previous and not crossing_seam)
            # Stage 7 seam stairs sit side by side: stepping along them
            # from one to the next keeps the player on this floor.
            or (stage_num in d.SEAM_STAGES and player.y == previous[1] and not crossing_seam)
        )
        else _handle_floor_transition(current, floors, player, floor, checkpoint)
    )
    if transition_message is not None:
        if floor_before != floor[0]:
            _scatter_waiting_members(
                stage_num, floors, player, floor_before, movement_destination, floor[0],
            )
        if stage_num in d.IRIS_RATION_STAGES and floor_before != floor[0]:
            stage7.return_waiting_iris(floors, player, floor[0])
        transition_kind = floor_transition_kind(
            floors, floor_before, floor[0], (player.x, player.y)
        )
        if transition_kind is not None:
            _emit(
                events,
                FloorChanged(floor_before, transition_kind, floor[0], movement_destination),
            )
        if repeat_stop_reasons is not None:
            repeat_stop_reasons.add("floor_transition")
        event_message = prefer_event_message(event_message, transition_message)
        if trace is not None:
            trace.record_contact(
                {"type": "stairs", "from_floor": floor_before, "to_floor": floor[0]}
            )
            trace.record_checkpoint("stairs", (player.x, player.y), floor[0])

    _process_respawn_queue(
        floors, player, floor, queue, turn, trace=trace, stage_num=stage_num,
        juggernaut=juggernaut,
    )
    if stage_num == 6:
        spawned = stage6.advance_spawns(floors, player, floor[0], turn)
        if trace is not None:
            for spawned_floor, monster in spawned or ():
                trace.add_world_event({
                    "type": "spawn", "kind": "monster",
                    "id": d.monster_type_key(monster),
                    "at": [monster.x, monster.y], "floor": spawned_floor,
                })
    if player.rescue_stage or player.members:
        stage56.sync_members(
            player, previous, direction,
            reset=(floor[0] != initial_floor
                   or (player.x, player.y) != movement_destination
                   or (wall_result is not None and wall_result.result == "pegasus_phase")),
            current=floors[floor[0]] if stage_num == 6 else None,
            floor_index=floor[0],
        )
    if player.rescue_stage:
        stage56.explore_with_cat(floors[floor[0]], player)
    if (
        stage_num == 5
        and floor[0] == floor_before
        and (player.x, player.y) != previous
        and (player.x, player.y) == movement_destination
    ):
        line = stage5.trial_member_line(floors[floor[0]], player)
        if line is not None:
            if repeat_stop_reasons is not None:
                repeat_stop_reasons.add("member_dialogue")
            return (-2, line)
    return (MESSAGE_TICKS, event_message) if event_message else None


def observe_world(
    floors: list[Floor], player: d.Player, floor_index: int,
    torch_radius: int,
) -> list[list[int]]:
    """Update exploration and discoveries before the next player input."""
    current = floors[floor_index]
    visible = get_torched(player, torch_radius)
    reveal_entities_in_fov(player, current.entities, floor_index=floor_index)
    if current.contact_reveal is not None:
        x, y = current.contact_reveal
        current.seen[y][x] = 1
    for y, row in enumerate(visible):
        for x, value in enumerate(row):
            current.seen[y][x] |= value
    if d.has_member(player, d.MEMBER_ROGUE):
        for entity in current.entities:
            if (
                isinstance(entity, d.Collapse)
                and 0 <= entity.y < len(visible)
                and 0 <= entity.x < len(visible[entity.y])
                and visible[entity.y][entity.x]
            ):
                _reveal_collapse_pits(floors, floor_index, entity)
    stage56.reveal_rogue_monsters(current, player, visible)
    if d.has_member(player, d.MEMBER_DUNGEON_EXPLORER):
        stage56.reveal_scholar_features(current, current.seen)
    _reveal_paired_stair_cells(floors)
    if d.has_member(player, d.MEMBER_FAIRY_SEER):
        for known_floor in floors:
            for entity in known_floor.entities:
                if (isinstance(entity, d.Fairy)
                        and known_floor.seen[entity.y][entity.x]):
                    entity.revealed = True
    return visible


def _field_for_display(floors: list[Floor], floor_index: int, player: d.Player) -> list[list[str]]:
    """Render open pit landings for D without changing their terrain identity."""
    current = floors[floor_index]
    if floor_index == 0 or not d.has_member(player, d.MEMBER_DUNGEON_EXPLORER):
        return current.field
    upper = floors[floor_index - 1]
    visible = [row.copy() for row in current.field]
    for y, row in enumerate(visible):
        for x, cell in enumerate(row):
            if (cell == d.CHAR_PIT_LANDING and current.seen[y][x]
                    and upper.field[y][x] == d.CHAR_COLLAPSE):
                row[x] = d.CHAR_PIT_UP_MARKER
    return visible


def floor_transition_kind(
    floors: list[Floor], from_floor: int, to_floor: int, point: d.Point
) -> Optional[str]:
    """How the player just changed floors, landing at `point`: "down" or "up"
    by stairs, "fall" through a pit, "climb" out of one (with the Dungeon
    Explorer). None when the floor did not change."""
    if from_floor == to_floor:
        return None
    x, y = point
    if to_floor > from_floor and floors[from_floor].field[y][x] == d.CHAR_COLLAPSE:
        return "fall"
    if to_floor < from_floor and floors[to_floor].field[y][x] == d.CHAR_COLLAPSE:
        return "climb"
    return "down" if to_floor > from_floor else "up"


def respawn_glow_cells(current: Floor) -> set[d.Point]:
    """Respawn light columns to draw: the player's and the monsters'/fairies'."""
    monster_positions = {
        (entity.x, entity.y) for entity in current.entities
        if isinstance(entity, d.Monster) and entity.active
    }
    cells = set(current.respawn_glows) & monster_positions
    if current.player_respawn_glow is not None:
        cells.add(current.player_respawn_glow)
    return cells


def _stage_draw_options(
    stage_num: int,
    floors: list[Floor],
    view_floor: int,
    single_floor_stage: bool,
    show_floor_label: bool,
) -> dict[str, Any]:
    if single_floor_stage:
        return {}
    if stage_num == 8:
        # The placeholder tutorial has no monsters yet.
        return {"stage_roster": []}
    if stage_num == 9:
        return {
            "floor_label": f"{view_floor + 1}/{len(floors)}",
            "stage_roster": d.STAGE9_ROSTER_TRIBES,
        }
    if stage_num in (5, 6, 7):
        return {
            "stage_roster": (d.STAGE7_ROSTER_TRIBES if stage_num == 7
                             else d.MEMBER_STAGE_ROSTER_TRIBES),
            "floor_label": f"{view_floor + 1}/{len(floors)}",
            "view_floor": view_floor,
        }
    options: dict[str, Any] = {
        "stage_roster": d.STAGE3_ROSTER_TRIBES
        if stage_num == 3
        else d.STAGE4_ROSTER_TRIBES,
    }
    if show_floor_label or stage_num in d.ELF_STAGES:
        options["floor_label"] = f"{view_floor + 1}/{len(floors)}"
    return options


def run_game(
    ui: Any,
    seed_str: str,
    debug_show_entities: bool = False,
    trace: Optional[TraceRecorder] = None,
    config: Optional[GameConfig] = None,
    stage_num: int = 3,
) -> None:
    from .game_session import GameSession, stage_start_message
    from .presentation import (
        iris_ration_events,
        play_defeat_effects,
        play_iris_ration,
        play_turn_events,
    )

    prepare_display = getattr(ui, "prepare_stage_display", None)
    if prepare_display is not None:
        prepare_display(stage_start_message(stage_num)[1])
    session = GameSession(
        stage_num,
        config,
        seed_str=seed_str,
        trace=trace,
        debug_show_entities=debug_show_entities,
    )
    session.floor_pair_view = bool(getattr(ui, "supports_floor_pair_view", False))
    stage8_intro = session.stage8_intro()
    present_stage8_intro = getattr(ui, "present_stage8_intro", None)
    if stage8_intro is not None and present_stage8_intro is not None:
        present_stage8_intro(*stage8_intro)
    view_floor = 0
    track_juggernaut = False
    while session.phase == "playing":
        if session.player.lp <= 0 and not session.iris_rescue_pending:
            _stop_movement_repeat(ui)
            session._finish()
            break
        session.advance_message()
        ui.draw_stage(
            **session.view(
                view_floor,
                map_mode=getattr(ui, "map_mode", False),
                farthest_preview=getattr(ui, "farthest_preview", False),
            )
        )
        move = ui.input_direction()
        if session.juggernaut is not None and move == "v":
            track_juggernaut = not track_juggernaut
            view_floor = (
                stage9.floor_index(session.juggernaut.position)
                if track_juggernaut else session.floor[0]
            )
            continue
        using_return_key = move == "b"
        if using_return_key:
            move = session.return_direction()
            if move is None:
                continue
        if move is None:
            session.quit(unfinished=getattr(ui, "ran_dry", False))
            return
        if getattr(ui, "escape_check_requested", False):
            ui.escape_check_requested = False
            confirm = getattr(ui, "confirm_game_over", None)
            if session.quit_check() and confirm is not None:
                if confirm() is True:
                    _stop_movement_repeat(ui)
                    session.quit()
                    return
                ui.farthest_preview = True
                view_floor = session.floor[0]
                session.end_floor_pair_browse()
                continue
        if getattr(ui, "floor_view_reset_requested", False):
            view_floor = session.floor[0]
            session.end_floor_pair_browse()
            ui.floor_view_reset_requested = False
        if move == (0, 0):
            continue
        if getattr(ui, "farthest_preview", False):
            ui.farthest_preview = False
        if not using_return_key and getattr(ui, "shift_direction", False):
            track_juggernaut = False
            if session.shows_floor_pairs():
                if move[1]:
                    session.shift_floor_pair(move[1])
            else:
                view_floor = max(0, min(len(session.floors) - 1, view_floor + move[1]))
            continue
        result = session.step(
            move,
            repeat=getattr(ui, "input_was_repeat", False),
            auto_repeat_stop=(getattr(ui, "input_was_mouse", False)
                              or getattr(ui, "auto_repeat_stop_enabled", True)),
            mouse_move=getattr(ui, "input_was_mouse", False),
            mouse_target=getattr(ui, "input_mouse_target", None),
            map_mode=getattr(ui, "map_mode", False),
        )
        if getattr(ui, "input_was_mouse", False):
            ui.finish_mouse_step(result, session.player)
        if result.stop_repeat:
            _stop_movement_repeat(ui)
        present = getattr(ui, "present_turn", None)
        if present is not None:
            if present(result, session.view()) is False:
                if session.phase == "playing":
                    session.quit()
                return
        else:
            play_turn_events(ui, result, session.player, stage_num)
            if any(isinstance(event, Combat) and event.won
                   and event.floor == result.floor_after
                   and (event.boss_at is not None or event.core_at is not None)
                   for event in result.events):
                ui.draw_stage(**session.view(result.floor_after))
                play_defeat_effects(ui, result)
            if iris_ration_events(result):
                ui.draw_stage(**session.view(result.floor_after))
                play_iris_ration(ui, result)
        view_floor = (
            stage9.floor_index(session.juggernaut.position)
            if track_juggernaut and session.juggernaut is not None and not session.player.juggernaut_defeated
            else result.floor_after
        )
    calamity = session.core_calamity()
    present_calamity = getattr(ui, "present_core_calamity", None)
    if calamity is not None and present_calamity is not None:
        present_calamity(*calamity)
    view_floor = session.floor[0] if session.juggernaut is None else view_floor
    while True:
        ui.draw_stage(
            **session.view(view_floor, map_mode=getattr(ui, "map_mode", False))
        )
        input_game_over = getattr(ui, "input_game_over", None)
        key = input_game_over() if input_game_over is not None else ui.input_alphabet()
        if key is None:
            return
        if key == "m":
            if hasattr(ui, "map_mode"):
                ui.map_mode = True
            else:
                session.debug_show_entities = True
        elif key == "s":
            session.message = (-1, session.seed_message())
        elif isinstance(key, tuple) and len(key) == 3:
            _, dy, shifted = key
            if shifted and session.shows_floor_pairs():
                if dy:
                    session.shift_floor_pair(dy)
            elif shifted:
                view_floor = max(0, min(len(session.floors) - 1, view_floor + dy))
