"""Stage 8: tutorial introducing Stage 9's Mason barricades and Mini-Juggernauts.

Standalone single-screen puzzle (no combat, no stairs, no enemy parties) based on
the verified compact C3 layout (37x13 centered inside the 75x22 field).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from . import defs as d
from .i18n import trp
from .stage_types import Floor
from .utils import rand

INNER_WIDTH = 35
ARENA_WIDTH = INNER_WIDTH + 2  # 37 (west wall + 35 floor + east wall)
ARENA_HEIGHT = 13  # y = 0..12 (y=0 open north, y=12 south wall)
X_OFFSET = (d.FIELD_WIDTH - ARENA_WIDTH) // 2  # 19 (arena spans x=19..55)
UPPER_Y = 3
LOWER_Y = 7
SOUTH_Y = ARENA_HEIGHT - 1

UPPER_XS: tuple[int, ...] = tuple(X_OFFSET + x for x in (3, 12, 24, 33))
LOWER_XS: tuple[int, int] = (X_OFFSET + 14, X_OFFSET + 22)
OPENINGS: tuple[d.Point, ...] = (
    (LOWER_XS[0], LOWER_Y),
    (LOWER_XS[1], LOWER_Y),
    *((x, UPPER_Y) for x in UPPER_XS),
)
# Outer upper openings are already open before the intro; the center two upper
# openings and both lower openings are blown open by the exploding device.
BREACHED_OPENINGS: tuple[d.Point, ...] = (
    (LOWER_XS[0], LOWER_Y),
    (LOWER_XS[1], LOWER_Y),
    (UPPER_XS[1], UPPER_Y),
    (UPPER_XS[2], UPPER_Y),
)
OPENING_INDEX: dict[d.Point, int] = {pt: i for i, pt in enumerate(OPENINGS)}

MACHINE_POS: d.Point = (X_OFFSET + 18, 4)
# Two empty cells (mx-2, mx-3) to the left of the `[=]` machine (mx-1..mx+1).
RESEARCHER_START: d.Point = (MACHINE_POS[0] - 4, MACHINE_POS[1])
START_MASON: d.Point = (X_OFFSET + 18, 6)
START_PLAYER: d.Point = (X_OFFSET + 20, 6)

MOVE_INTERVAL = 2
START_TURN = 2
MIN_ROW_GAP = 2
MIN_N_DIST = 2
MAX_N_DX = 12
EXCLUDE_BOTH_NEAR_LOWER_DIST = 4

DIRECTIONS: tuple[d.Point, ...] = ((0, -1), (-1, 0), (1, 0), (0, 1))  # N, W, E, S
FACINGS: dict[d.Point, str] = {(0, 1): "down", (0, -1): "up", (-1, 0): "left", (1, 0): "right"}


def in_arena(x: int, y: int) -> bool:
    return 0 <= y < ARENA_HEIGHT and X_OFFSET <= x < X_OFFSET + ARENA_WIDTH


def visible_mask() -> list[list[int]]:
    """Full visibility inside the 37x13 facility, blank outside."""
    return [
        [1 if in_arena(x, y) else 0 for x in range(d.FIELD_WIDTH)]
        for y in range(d.FIELD_HEIGHT)
    ]


def _manhattan(a: d.Point, b: d.Point) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def valid_spawn_pairs() -> list[tuple[d.Point, d.Point]]:
    """All 2,930 provably solvable (N1, N2) starting pairs for the C3 layout."""
    start_y = LOWER_Y + MIN_ROW_GAP
    cells = [
        (x, y)
        for y in range(start_y, SOUTH_Y)
        for x in range(X_OFFSET + 1, X_OFFSET + ARENA_WIDTH - 1)
    ]
    l1, l2 = OPENINGS[0], OPENINGS[1]
    pairs: list[tuple[d.Point, d.Point]] = []
    for i, a in enumerate(cells):
        for b in cells[i + 1 :]:
            if _manhattan(a, b) < MIN_N_DIST or abs(a[0] - b[0]) > MAX_N_DX:
                continue
            if (
                (_manhattan(a, l1) <= EXCLUDE_BOTH_NEAR_LOWER_DIST
                 and _manhattan(b, l2) <= EXCLUDE_BOTH_NEAR_LOWER_DIST)
                or (_manhattan(a, l2) <= EXCLUDE_BOTH_NEAR_LOWER_DIST
                    and _manhattan(b, l1) <= EXCLUDE_BOTH_NEAR_LOWER_DIST)
            ):
                continue
            pairs.append((a, b))
    return pairs


@dataclass
class MiniJuggernaut:
    pos: d.Point
    avoid_opening: int | None = None


@dataclass(frozen=True)
class StepOutcome:
    blocked_wall: bool = False
    stop_repeat: bool = False
    message: tuple[int, str] | None = None


class Stage8State:
    """Dedicated turn state for Stage 8's Mini-Juggernauts and barricades."""

    def __init__(self, juggernauts: list[MiniJuggernaut]):
        self.juggernauts = juggernauts
        self.contained = False
        self.escaped = False

    def juggernaut_cells(self) -> set[d.Point]:
        return {jug.pos for jug in self.juggernauts}

    def glyphs(self) -> tuple[tuple[d.Point, str], ...]:
        return tuple((jug.pos, "N") for jug in self.juggernauts)

    def barricade_glyphs(self, field: list[list[str]]) -> tuple[tuple[d.Point, str], ...]:
        markers = [
            (pt, ".")
            for pt in OPENINGS
            if field[pt[1]][pt[0]] == d.CHAR_FLOOR
        ]
        if field[MACHINE_POS[1]][MACHINE_POS[0]] == d.CHAR_FLOOR:
            markers.append((MACHINE_POS, ":"))
        return tuple(markers)

    def _is_blocked(
        self, field: list[list[str]], x: int, y: int, extra_opening: int | None = None,
    ) -> bool:
        if not in_arena(x, y):
            return True
        if field[y][x] in (d.CHAR_WALL, d.CHAR_BARRICADE):
            return True
        return extra_opening is not None and (x, y) == OPENINGS[extra_opening]

    def _bfs_to_north(
        self,
        field: list[list[str]],
        start: d.Point,
        *,
        extra_opening: int | None = None,
        extra_blocked: set[d.Point] | frozenset[d.Point] = frozenset(),
    ) -> list[d.Point]:
        if start[1] == 0:
            return []
        prev: dict[d.Point, d.Point] = {start: start}
        pending: deque[d.Point] = deque([start])
        while pending:
            cx, cy = pending.popleft()
            for dx, dy in DIRECTIONS:
                nxt = (cx + dx, cy + dy)
                if nxt in prev or nxt in extra_blocked:
                    continue
                if self._is_blocked(field, nxt[0], nxt[1], extra_opening=extra_opening):
                    continue
                prev[nxt] = (cx, cy)
                if nxt[1] == 0:
                    path: list[d.Point] = []
                    cur = nxt
                    while cur != start:
                        path.append(cur)
                        cur = prev[cur]
                    return path[::-1]
                pending.append(nxt)
        return []

    def _effective_avoid(self, field: list[list[str]], jug: MiniJuggernaut) -> int | None:
        if jug.avoid_opening is not None:
            _, oy = OPENINGS[jug.avoid_opening]
            if jug.pos[1] < oy:
                jug.avoid_opening = None
        if jug.avoid_opening is not None:
            if self._bfs_to_north(field, jug.pos, extra_opening=jug.avoid_opening):
                return jug.avoid_opening
            jug.avoid_opening = None
        return None

    def route(self, field: list[list[str]]) -> tuple[d.Point, ...]:
        seen: set[d.Point] = set()
        points: list[d.Point] = []
        for jug in self.juggernauts:
            avoid = self._effective_avoid(field, jug)
            for pt in self._bfs_to_north(field, jug.pos, extra_opening=avoid):
                if pt not in seen:
                    seen.add(pt)
                    points.append(pt)
        return tuple(points)

    def bodies(self, field: list[list[str]]) -> tuple[tuple[d.Point, str], ...]:
        """Each Mini-Juggernaut's cell and the way it faces: toward the next
        step of its forecast route, up when it has none (for the sprite GUI)."""
        result = []
        for jug in self.juggernauts:
            avoid = self._effective_avoid(field, jug)
            path = self._bfs_to_north(field, jug.pos, extra_opening=avoid)
            step = (path[0][0] - jug.pos[0], path[0][1] - jug.pos[1]) if path else (0, -1)
            result.append((jug.pos, FACINGS.get(step, "up")))
        return tuple(result)

    def is_contained(self, field: list[list[str]]) -> bool:
        return all(not self._bfs_to_north(field, jug.pos) for jug in self.juggernauts)

    def _advance_one(
        self, field: list[list[str]], index: int, player_pos: d.Point,
    ) -> str:
        jug = self.juggernauts[index]
        other_pos = self.juggernauts[1 - index].pos
        avoid = self._effective_avoid(field, jug)
        path = self._bfs_to_north(field, jug.pos, extra_opening=avoid)
        if not path:
            return ""
        pref = path[0]
        if pref != other_pos and pref != player_pos:
            jug.pos = pref
            return ""

        x, y = jug.pos
        if pref == other_pos:
            heading = next((OPENING_INDEX[pt] for pt in path if pt in OPENING_INDEX), None)
            if heading is not None and self._bfs_to_north(field, jug.pos, extra_opening=heading):
                jug.avoid_opening = heading
            bdx, bdy = pref[0] - x, pref[1] - y
            for rdx, rdy in ((-bdx, -bdy), (0, 1), (-bdy, bdx), (bdy, -bdx)):
                rx, ry = x + rdx, y + rdy
                if (
                    not self._is_blocked(field, rx, ry)
                    and (rx, ry) != other_pos
                    and (rx, ry) != player_pos
                ):
                    jug.pos = (rx, ry)
                    return trp("-- A Mini-Juggernaut bumped the other and turned back.", 5)
            return ""

        alt = self._bfs_to_north(
            field, jug.pos, extra_opening=avoid, extra_blocked={other_pos, player_pos},
        )
        if alt and alt[0] != other_pos and alt[0] != player_pos:
            jug.pos = alt[0]
        return ""

    def step(
        self, floor: Floor, player: d.Player, move: d.Point, turn_after: int,
    ) -> StepOutcome:
        """Resolve one Stage 8 turn: player move, Mason join/barricade, clear check, N moves."""
        field = floor.field
        dx, dy = move
        nx, ny = player.x + dx, player.y + dy
        blocked_wall = False
        stop_repeat = False
        message: tuple[int, str] | None = None

        if not in_arena(nx, ny) or field[ny][nx] == d.CHAR_WALL:
            blocked_wall = True
            stop_repeat = True
        elif (nx, ny) in self.juggernaut_cells():
            stop_repeat = True
            message = (5, trp("-- Blocked by a Mini-Juggernaut.", 5))
        elif field[ny][nx] == d.CHAR_BARRICADE and not d.has_member(player, d.MEMBER_MASON):
            blocked_wall = True
            stop_repeat = True
        else:
            prev = (player.x, player.y)
            player.x, player.y = nx, ny
            player.facing = move

            waiting_mason = next(
                (
                    entity for entity in floor.entities
                    if isinstance(entity, d.PartyMember)
                    and entity.role == d.MEMBER_MASON
                    and (entity.x, entity.y) == (nx, ny)
                ),
                None,
            )
            if waiting_mason is not None:
                floor.entities.remove(waiting_mason)
                waiting_mason.x, waiting_mason.y = prev
                player.members.append(waiting_mason)
                player.joined_members.add(d.MEMBER_MASON)
                player.seen_members.add(d.MEMBER_MASON)
                stop_repeat = True
                message = (
                    7,
                    trp("-- The Mason joined you! Step on openings to build or remove barricades.", 7),
                )
            elif d.has_member(player, d.MEMBER_MASON):
                for member in player.members:
                    if member.role == d.MEMBER_MASON:
                        member.x, member.y = prev
                if (nx, ny) in OPENING_INDEX:
                    if field[ny][nx] == d.CHAR_BARRICADE:
                        field[ny][nx] = d.CHAR_FLOOR
                        if floor.decor is not None:
                            floor.decor[ny][nx] = d.DECOR_NONE
                        floor.update_outer_wall_decor()
                        message = (5, trp("-- The Mason opened the barricade.", 5))
                    else:
                        field[ny][nx] = d.CHAR_BARRICADE
                        if floor.decor is not None:
                            floor.decor[ny][nx] = (
                                f"{d.DECOR_BARRICADE_PREFIX}ew-{'a' if nx % 2 == 0 else 'b'}"
                            )
                        floor.update_outer_wall_decor()
                        message = (5, trp("-- The Mason finished the barricade.", 5))

        if self.is_contained(field):
            self.contained = True
            player.stage8_contained = True
            return StepOutcome(blocked_wall=blocked_wall, stop_repeat=True, message=message)

        if turn_after >= START_TURN and (turn_after - START_TURN) % MOVE_INTERVAL == 0:
            player_pos = (player.x, player.y)
            for i in (0, 1):
                bump_msg = self._advance_one(field, i, player_pos)
                if bump_msg and message is None:
                    message = (5, bump_msg)
                if self.juggernauts[i].pos[1] == 0:
                    self.escaped = True
                    return StepOutcome(blocked_wall=blocked_wall, stop_repeat=True, message=message)

        return StepOutcome(blocked_wall=blocked_wall, stop_repeat=stop_repeat, message=message)


def intro_field(field: list[list[str]]) -> list[list[str]]:
    """Pre-explosion facility layout: only the two outer upper openings are open."""
    before = [row.copy() for row in field]
    for ox, oy in BREACHED_OPENINGS:
        before[oy][ox] = d.CHAR_WALL
    return before


def intro_barricade_glyphs() -> tuple[tuple[d.Point, str], ...]:
    """Openings visible before the explosion (only the two outer upper ones)."""
    return ((UPPER_XS[0], UPPER_Y), "."), ((UPPER_XS[3], UPPER_Y), ".")


def researcher_flee_path() -> tuple[d.Point, ...]:
    """Frames of the researcher (R) bolting west to U1 and north off the map."""
    rx, ry = RESEARCHER_START
    exit_x = UPPER_XS[0]
    path: list[d.Point] = []
    x = rx
    while x > exit_x:
        x = max(exit_x, x - 2)
        path.append((x, ry))
    for y in range(ry - 1, -1, -1):
        path.append((exit_x, y))
    return tuple(path)


IntroCell = tuple[d.Point, str, str]  # (pos, glyph, tone)
IntroPhase = tuple[float, tuple[tuple[IntroCell, ...], ...]]


def intro_phases(
    machine_pos: d.Point = MACHINE_POS,
    breached_points: tuple[d.Point, ...] = BREACHED_OPENINGS,
) -> tuple[IntroPhase, ...]:
    """ASCII animation frames shared by arlq-cli and arlq for Stage 8's intro."""
    mx, my = machine_pos
    rx, ry = RESEARCHER_START

    def machine_cells(core: str, bracket_tone: str, core_tone: str) -> tuple[IntroCell, ...]:
        return (
            ((mx - 1, my), "[", bracket_tone),
            ((mx, my), core, core_tone),
            ((mx + 1, my), "]", bracket_tone),
        )

    researcher = ((rx, ry), "R", "white")
    warmup = (
        0.20,
        (
            (*machine_cells("=", "cyan", "yellow"), researcher),
            (*machine_cells("*", "cyan", "yellow"), researcher),
            (*machine_cells("!", "yellow", "red"), researcher),
        ),
    )
    flee_frames = tuple(
        (
            *(machine_cells("!", "red", "red") if idx % 2 == 0 else machine_cells("*", "yellow", "red")),
            (pos, "R", "white"),
        )
        for idx, pos in enumerate(researcher_flee_path())
    )
    flee = (0.06, flee_frames)
    mid_cells: tuple[IntroCell, ...] = (
        ((mx, my), "*", "yellow"),
        ((mx - 1, my), "*", "red"),
        ((mx + 1, my), "*", "red"),
        *(
            (((mx + bx) // 2, (my + by) // 2), "*", "yellow")
            for bx, by in breached_points
        ),
    )
    impact_cells: tuple[IntroCell, ...] = (
        ((mx, my), "*", "red"),
        *((pt, "*", "red") for pt in breached_points),
    )
    blast = (0.14, (mid_cells, impact_cells))
    return warmup, flee, blast


def build() -> tuple[list[Floor], d.Player, Stage8State]:
    """Build the Stage 8 single-screen tutorial floor, player, Mason, and Mini-Juggernauts."""
    field = [[d.CHAR_WALL] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
    for y in range(SOUTH_Y):
        for x in range(X_OFFSET + 1, X_OFFSET + ARENA_WIDTH - 1):
            field[y][x] = d.CHAR_FLOOR
    for x in range(X_OFFSET + 1, X_OFFSET + ARENA_WIDTH - 1):
        field[UPPER_Y][x] = d.CHAR_WALL
        field[LOWER_Y][x] = d.CHAR_WALL
    for ox, oy in OPENINGS:
        field[oy][ox] = d.CHAR_FLOOR

    mason = d.PartyMember(START_MASON[0], START_MASON[1], d.MEMBER_MASON, origin_floor=0)
    floor = Floor(
        field,
        [mason],
        visible_mask(),
        START_PLAYER,
        (0, 0),
        None,
    )
    mx, my = MACHINE_POS
    if floor.decor is not None:
        floor.decor[my][mx] = f"{d.DECOR_RUBBLE_PREFIX}a"
        # The lower partition, breached openings included (walls before the
        # explosion), is a cage's bars.
        for x in range(X_OFFSET + 1, X_OFFSET + ARENA_WIDTH - 1):
            floor.decor[LOWER_Y][x] = d.DECOR_CAGE_BARS

    pairs = valid_spawn_pairs()
    a, b = pairs[rand.randrange(len(pairs))]
    state = Stage8State([MiniJuggernaut(a), MiniJuggernaut(b)])
    player = d.Player(*START_PLAYER, 1, d.LP_INIT)
    return [floor], player, state
