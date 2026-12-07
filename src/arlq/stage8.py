"""Stage 8 terrain and the Calamity’s movement rules."""

from collections import deque

from . import defs as d
from .arlq import create_field
from .defs import CHAR_FLOOR, FIELD_HEIGHT, FIELD_WIDTH, Point
from .stage_types import Floor

FLOOR_STRIDE = FIELD_HEIGHT - 1
FLOOR_COUNT = 3
SOUTH_ROW = FLOOR_COUNT * FLOOR_STRIDE
MOVE_INTERVAL = 4
BREAK_TURNS = 6
START = (10, SOUTH_ROW - 2)
EXIT = (32, 0)
START_PLAYER = (EXIT[0], 1)
DIRECTIONS = ((0, -1), (-1, 0), (1, 0), (0, 1))
OPENINGS = ((EXIT[0],), (20, 54), (10, 54))
BARRICADE = "B"
RUBBLE = ":"
BLOCKERS = (d.CHAR_WALL, d.CHAR_GOLEM_WALL, BARRICADE)


def _shared_wall(openings: tuple[int, ...]) -> list[str]:
    row = ["#"] * FIELD_WIDTH
    for x in openings:
        row[x:x + 2] = [CHAR_FLOOR] * 2
    return row


def floor_index(point: Point) -> int:
    # A northbound body on a shared row has already entered the upper floor.
    return max(0, (point[1] - 1) // FLOOR_STRIDE)


def _calamity_cells(point: Point) -> tuple[Point, ...]:
    x, y = point
    return point, (x + 1, y), (x, y + 1), (x + 1, y + 1)


def _shortest_route(
    field: list[list[str]], start: Point, goals: set[Point]
) -> list[Point]:
    if not goals:
        return []
    north_row = floor_index(start) * FLOOR_STRIDE
    south_row = north_row + FLOOR_STRIDE
    previous: dict[Point, Point] = {start: start}
    pending = deque([start])
    while pending:
        point = pending.popleft()
        if point in goals:
            route = []
            while point != start:
                route.append(point)
                point = previous[point]
            return route[::-1]
        for dx, dy in DIRECTIONS:
            x, y = neighbor = point[0] + dx, point[1] + dy
            if neighbor in previous or not (0 <= x < FIELD_WIDTH - 1 and north_row <= y < south_row):
                continue
            if any(field[cy][cx] in BLOCKERS for cx, cy in _calamity_cells(neighbor)):
                continue
            previous[neighbor] = point
            pending.append(neighbor)
    return []


def _goals(floor: int) -> set[Point]:
    return {(x, floor * FLOOR_STRIDE) for x in OPENINGS[floor]}


def _has_initial_routes(field: list[list[str]]) -> bool:
    return all(
        _shortest_route(field, entry, _goals(floor))
        for floor in range(FLOOR_COUNT)
        for entry in ({START} if floor == FLOOR_COUNT - 1 else _goals(floor + 1))
    )


def _make_field() -> list[list[str]]:
    # Three-cell doorways leave room for the 2x2 footprint at clipped room corners.
    field: list[list[str]] = []
    for _ in range(FLOOR_COUNT):
        floor_field, _, _ = create_field(3, 3, "#")
        field.extend(floor_field[:-1])
    field.append(_shared_wall(()))
    for floor, openings in enumerate(OPENINGS):
        y = floor * FLOOR_STRIDE
        field[y] = _shared_wall(openings)
        for x in openings:
            field[y + 1][x:x + 2] = [CHAR_FLOOR] * 2
            if y:
                field[y - 1][x:x + 2] = [CHAR_FLOOR] * 2
    for row in field:
        row[0] = row[-1] = "#"

    if not _has_initial_routes(field):
        raise RuntimeError("Stage 8 maze has no route to the surface")
    return field


class Calamity:
    def __init__(self, field: list[list[str]]):
        self.position = START
        self.original_field = [row.copy() for row in field]
        self.next_turn = MOVE_INTERVAL
        self.breaking: list[Point] = []
        self._enter_floor(field)

    def _enter_floor(self, field: list[list[str]]) -> None:
        self.goals = _goals(floor_index(self.position))
        self.route = deque(
            _shortest_route(field, self.position, self.goals)
            or _shortest_route(self.original_field, self.position, self.goals)
        )

    def advance(self, field: list[list[str]], turn: int) -> str:
        if turn < self.next_turn:
            return ""
        self.next_turn = turn + MOVE_INTERVAL
        if self.breaking:
            for x, y in self.breaking:
                field[y][x] = RUBBLE
            self.breaking.clear()
            return "Wall breached"

        if not self.route:
            self.route = deque(_shortest_route(field, self.position, self.goals))
            if not self.route:
                return "No route"

        blocked = [
            (x, y) for x, y in _calamity_cells(self.route[0])
            if field[y][x] in BLOCKERS
        ]
        event = ""
        blocked_by_fragment = any(field[y][x] == d.CHAR_GOLEM_WALL for x, y in blocked)
        if len(blocked) == 2 or blocked_by_fragment:
            goal = self.route[-1]
            detour = _shortest_route(field, self.position, {goal})
            if not detour:
                detour = _shortest_route(field, self.position, self.goals - {goal})
                if detour:
                    self.goals.remove(goal)
                elif not blocked_by_fragment:
                    self.goals = {goal}
            if detour:
                self.route = deque(detour)
                blocked.clear()
                event = "Detouring"
            elif blocked_by_fragment:
                self.route.clear()
                return "No route"
        if blocked:
            self.breaking = blocked
            duration = BREAK_TURNS * len(blocked)
            self.next_turn = turn + duration
            return f"Breaking {len(blocked)} cells"

        previous_floor = floor_index(self.position)
        self.position = self.route.popleft()
        if self.position != EXIT and floor_index(self.position) != previous_floor:
            self._enter_floor(field)
        return event


def build() -> tuple[list[Floor], d.Player, Calamity]:
    field = _make_field()
    floors = []
    for index in range(FLOOR_COUNT):
        top = index * FLOOR_STRIDE
        terrain = [row.copy() for row in field[top:top + FIELD_HEIGHT]]
        up_stairs = [(x + dx, 0) for x in OPENINGS[index] for dx in (0, 1)] if index else []
        down_stairs = [
            (x + dx, FLOOR_STRIDE) for x in OPENINGS[index + 1] for dx in (0, 1)
        ] if index + 1 < FLOOR_COUNT else []
        for x, y in up_stairs:
            terrain[y][x] = d.CHAR_STAIRS_UP
        for x, y in down_stairs:
            terrain[y][x] = d.CHAR_STAIRS_DOWN
        floors.append(Floor(
            field=terrain, entities=[], seen=[[0] * FIELD_WIDTH for _ in terrain],
            up=START_PLAYER if index == 0 else up_stairs[0],
            down=down_stairs[0] if down_stairs else (0, 0),
            island=None, up_stairs=up_stairs, down_stairs=down_stairs,
        ))
    return floors, d.Player(*START_PLAYER, 1, d.LP_INIT), Calamity(field)


def terrain(floors: list[Floor]) -> list[list[str]]:
    return [row for floor in floors[:-1] for row in floor.field[:-1]] + floors[-1].field


def glyphs(calamity: Calamity, floor: int) -> tuple[tuple[Point, str], ...]:
    top = floor * FLOOR_STRIDE
    return tuple(
        ((x, y - top), glyph)
        for (x, y), glyph in zip(_calamity_cells(calamity.position), "Cccc")
        if top <= y < top + FIELD_HEIGHT
    )
