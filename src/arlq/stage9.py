"""Stage 9 terrain and the Juggernaut’s movement rules."""

from __future__ import annotations

import heapq
from collections import Counter, deque
from copy import copy
from itertools import count

from . import defs as d, stage7, stage56
from .bridgehead import place_bridgehead
from .defs import CHAR_FLOOR, FIELD_HEIGHT, FIELD_WIDTH, Point
from .i18n import trp
from .stage_maze import generate_floor_field, tile_at
from .stage_types import Floor
from .stage_world import _has_spawn_position, _spawn
from .utils import player_spawn_exclusion, rand

FLOOR_STRIDE = FIELD_HEIGHT - 1
FLOOR_COUNT = len(d.STAGE9_ROSTER)
SOUTH_ROW = FLOOR_COUNT * FLOOR_STRIDE
MOVE_INTERVAL = 5
START_TURN = 250
EXTRA_CORRIDORS = 3
BREAK_TURNS = 6
START = (10, SOUTH_ROW - 2)
START_PLAYER = (32, 1)
DIRECTIONS = ((0, -1), (-1, 0), (1, 0), (0, 1))
DIAGONALS = ((-1, -1), (-1, 1), (1, -1), (1, 1))
OPENINGS = ((), (10, 54), (20, 54), (10, 54))
RUBBLE = ":"
_BREAKABLE_CHARS = (d.CHAR_WALL, d.CHAR_GOLEM_WALL, d.CHAR_BARRICADE, d.CHAR_BRIDGEHEAD)
# What routes go around. Golem fragments are not: the Juggernaut breaks
# them where its route meets them, as it does a wall when breaching.
_ROUTE_BLOCKERS = (d.CHAR_WALL, d.CHAR_BARRICADE, d.CHAR_BRIDGEHEAD)


def _shared_wall(openings: tuple[int, ...]) -> list[str]:
    row = ["#"] * FIELD_WIDTH
    for x in openings:
        row[x:x + 2] = [CHAR_FLOOR] * 2
    return row


def floor_index(point: Point) -> int:
    # A northbound body on a shared row has already entered the upper floor.
    return max(0, (point[1] - 1) // FLOOR_STRIDE)


def _juggernaut_cells(point: Point) -> tuple[Point, ...]:
    x, y = point
    return point, (x + 1, y), (x, y + 1), (x + 1, y + 1)


def _room_boundary(point: Point) -> bool:
    x, y = point
    return y % (d.TILE_HEIGHT + 1) == 0 or (
        (x - d.FIELD_X_MARGIN) % (d.TILE_WIDTH + 1) == 0
    )


def _barricade_site(floor: Floor, x: int, y: int) -> bool:
    return (
        0 < y < FLOOR_STRIDE
        and (x + y) % 2 == 0
        and _room_boundary((x, y))
        and floor.field[y][x] == CHAR_FLOOR
    )


def is_rubble(value: str) -> bool:
    return value.startswith((d.DECOR_RUBBLE_PREFIX, d.DECOR_BRIDGEHEAD_RUINS_PREFIX))


class Construction:
    def advance(
        self, floors: list[Floor], player: d.Player, juggernaut: Juggernaut,
        previous_floor: int, previous: Point,
    ) -> tuple[int, str] | None:
        floor = player.current_floor
        x, y = player.x, player.y
        if (
            not d.has_member(player, d.MEMBER_MASON)
            or floor != previous_floor
            or max(abs(x - previous[0]), abs(y - previous[1])) != 1
        ):
            return None

        point = (x, floor * FLOOR_STRIDE + y)
        current = floors[floor]
        if current.field[y][x] == d.CHAR_BARRICADE:
            current.field[y][x] = CHAR_FLOOR
            current.decor[y][x] = d.DECOR_NONE
            current.update_outer_wall_decor()
            return 5, trp("-- The Mason opened the barricade.", 5)
        if not _barricade_site(current, x, y) or point in _juggernaut_cells(juggernaut.position):
            return None
        current.decor[y][x] = d.DECOR_BARRICADE_PREFIX + d.barricade_look(x, y)
        current.field[y][x] = d.CHAR_BARRICADE
        current.update_outer_wall_decor()
        return 5, trp("-- The Mason finished the barricade.", 5)

    def finish_breach(self, floors: list[Floor], points: set[Point]) -> None:
        changed_floors = set()
        for x, y in points:
            index, local_y = divmod(y, FLOOR_STRIDE)
            floor = floors[index]
            if floor.field[local_y][x] != RUBBLE:
                continue
            bridgehead = floor.bridgehead
            if (
                bridgehead is not None
                and local_y == bridgehead[1]
                and bridgehead[0] <= x < bridgehead[0] + 2
            ):
                floor.bridgehead = None
                for bx, part in zip(range(bridgehead[0], bridgehead[0] + 2), "/\\"):
                    floor.field[local_y][bx] = CHAR_FLOOR
                    floor.decor[local_y][bx] = d.DECOR_BRIDGEHEAD_RUINS_PREFIX + part
                    floor.broken_walls.add((bx, local_y))
                changed_floors.add(index)
                continue
            # A broken shared edge wall becomes a stair like the others, with
            # no rubble.
            if local_y == 0 and index:
                stage7.open_seam(floors, index, (x, local_y))
            else:
                floor.field[local_y][x] = CHAR_FLOOR
                floor.decor[local_y][x] = d.DECOR_RUBBLE_PREFIX + d.rubble_look(x, local_y)
                floor.broken_walls.add((x, local_y))
                changed_floors.add(index)
        for index in changed_floors:
            floors[index].update_outer_wall_decor()

    def glyphs(self, floor: Floor, index: int, show_sites: bool) -> tuple[tuple[Point, str], ...]:
        markers = {}
        if show_sites:
            markers = {
                (x, y): "."
                for y in range(1, FLOOR_STRIDE)
                for x in range(len(floor.field[y]))
                if _barricade_site(floor, x, y)
            }
        markers.update(
            ((x, y), RUBBLE)
            for y, row in enumerate(floor.decor)
            for x, value in enumerate(row)
            if is_rubble(value) and floor.field[y][x] == CHAR_FLOOR
        )
        return tuple(markers.items())


def terrain(floors: list[Floor]) -> list[list[str]]:
    return [row for floor in floors[:-1] for row in floor.field[:-1]] + floors[-1].field


def _shortest_route(
    field: list[list[str]], start: Point, goals: set[Point],
    columns: range, rows: range, *, break_walls: bool = False,
) -> list[Point]:
    """The quickest route to a goal, in turns: a step takes MOVE_INTERVAL,
    and one that must break cells first takes BREAK_TURNS for each and one
    more interval (see Juggernaut.advance). Without breaks, this is the
    breadth-first route, ties going the same way."""
    if not goals:
        return []
    blockers = () if break_walls else _ROUTE_BLOCKERS
    previous: dict[Point, Point] = {start: start}
    turns = {start: 0}
    order = count()
    pending = [(0, next(order), start)]
    while pending:
        cost, _, point = heapq.heappop(pending)
        if cost > turns[point]:
            continue
        if point in goals:
            route = []
            while point != start:
                route.append(point)
                point = previous[point]
            return route[::-1]
        body = _juggernaut_cells(point)
        for dx, dy in DIRECTIONS:
            x, y = neighbor = point[0] + dx, point[1] + dy
            if x not in columns or y not in rows:
                continue
            cells = _juggernaut_cells(neighbor)
            if any(field[cy][cx] in blockers for cx, cy in cells):
                continue
            breaks = sum(
                field[cy][cx] in _BREAKABLE_CHARS and (cx, cy) not in body
                for cx, cy in cells
            )
            step = MOVE_INTERVAL + (BREAK_TURNS * breaks + MOVE_INTERVAL if breaks else 0)
            if neighbor in turns and turns[neighbor] <= cost + step:
                continue
            turns[neighbor] = cost + step
            previous[neighbor] = point
            heapq.heappush(pending, (cost + step, next(order), neighbor))
    return []


def _goals(floor: int) -> set[Point]:
    return {(x, floor * FLOOR_STRIDE) for x in OPENINGS[floor]}


def _has_initial_routes(field: list[list[str]]) -> bool:
    return all(
        _shortest_route(
            field, entry, _goals(floor), range(FIELD_WIDTH - 1),
            range(floor * FLOOR_STRIDE, (floor + 1) * FLOOR_STRIDE),
        )
        for floor in range(1, FLOOR_COUNT)
        for entry in ({START} if floor == FLOOR_COUNT - 1 else _goals(floor + 1))
    )


def _make_field() -> list[list[str]]:
    # Four-cell doorways leave room for the 2x2 footprint at clipped room corners.
    field: list[list[str]] = []
    for index, openings in enumerate(OPENINGS):
        south_openings = OPENINGS[index + 1] if index + 1 < FLOOR_COUNT else (START[0],)
        protected_rooms = {tile_at((x, 1)) for x in openings}
        protected_rooms.update(tile_at((x, FLOOR_STRIDE - 1)) for x in south_openings)
        floor_field, *_ = generate_floor_field(
            up_point=(openings[0], 1) if openings else START_PLAYER,
            down_point=(south_openings[0], FLOOR_STRIDE - 1),
            corridor_h_width=4,
            corridor_v_width=4,
            island_room_count=0,
            filled_room_count=(0, 1, 2, 2)[index],
            extra_corridors=EXTRA_CORRIDORS,
            protected_rooms=protected_rooms,
        )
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
        raise RuntimeError("Stage 9 maze has no initial route between floors")
    return field


class Juggernaut:
    level = d.STAGE9_JUGGERNAUT_LEVEL

    def __init__(self, field: list[list[str]]):
        self.position = START
        self.room = tile_at(START)
        self.previous_room: Point | None = None
        self.next_turn = START_TURN
        self.started = False
        self.breaking: list[Point] = []
        self._plan(field)

    @property
    def reached_surface(self) -> bool:
        return self.position[1] == 0

    def _route_to(
        self, field: list[list[str]], room: Point, *, break_walls: bool = False,
    ) -> list[Point]:
        column, row = self.room
        width, height = d.TILE_WIDTH + 1, d.TILE_HEIGHT + 1
        left = d.FIELD_X_MARGIN + column * width + 1
        top = row * height + 1
        # Keep the entire 2x2 body within these rooms. Stop just inside the target.
        columns = range(left, left + width - 2)
        rows = range(top, top + height - 2)
        if room[1] < 0:
            goals = {(x, 0) for x in columns}
            rows = range(0, rows.stop)
        elif room[1] < row:
            goals = {(x, top - 3) for x in columns}
            rows = range(top - 3, rows.stop)
        elif room[0] < column:
            goals = {(left - 3, y) for y in rows}
            columns = range(left - 3, columns.stop)
        else:
            goals = {(left + width, y) for y in rows}
            columns = range(left, left + width + 1)
        return _shortest_route(
            field, self.position, goals, columns, rows, break_walls=break_walls,
        )

    def _plan(self, field: list[list[str]]) -> None:
        column, row = self.room
        north = (column, row - 1)
        self.target_room = north
        route = self._route_to(field, north)
        self.breaching_north = False
        if not route:
            side_routes = []
            for side in ((column - 1, row), (column + 1, row)):
                if 0 <= side[0] < d.TILE_NUM_X and side != self.previous_room:
                    side_route = self._route_to(field, side)
                    if side_route:
                        side_routes.append((side, side_route))
            if side_routes:
                self.target_room, route = min(side_routes, key=lambda candidate: len(candidate[1]))
            else:
                route = self._route_to(field, north, break_walls=True)
                self.breaching_north = True
        self.route = deque(route)

    def _blocked_step(self, field: list[list[str]]) -> list[Point]:
        return [
            (x, y) for x, y in _juggernaut_cells(self.route[0])
            if field[y][x] in (*d.WALL_CHARS, d.CHAR_BRIDGEHEAD)
        ]

    def sync_breaking(self, field: list[list[str]], turn: int) -> None:
        if not self.breaking:
            return
        remaining = [
            (x, y) for x, y in self.breaking
            if field[y][x] in _BREAKABLE_CHARS
        ]
        if len(remaining) < len(self.breaking):
            self.breaking = remaining
            self.next_turn = min(
                self.next_turn,
                turn + (BREAK_TURNS * len(remaining) if remaining else 1),
            )

    def advance(self, field: list[list[str]], turn: int) -> str:
        self.sync_breaking(field, turn)
        if self.reached_surface or turn < self.next_turn:
            return ""
        self.next_turn = turn + MOVE_INTERVAL
        if self.breaking:
            for x, y in self.breaking:
                if field[y][x] in _BREAKABLE_CHARS:
                    field[y][x] = RUBBLE
            self.breaking.clear()
            return ""

        started_now = not self.started
        self.started = True
        event = trp("-- The Juggernaut has started moving!", 7) if started_now else ""
        blocked = self._blocked_step(field) if self.route else []
        if not self.route or (not self.breaching_north and any(
            field[y][x] in _ROUTE_BLOCKERS for x, y in blocked
        )):
            self._plan(field)
            if not self.route:
                return ""
            blocked = self._blocked_step(field)
        if blocked:
            self.breaking = blocked
            duration = BREAK_TURNS * len(blocked)
            self.next_turn = turn + duration
            return event or trp("-- The Juggernaut is breaking through a wall.", 5)

        self.position = self.route.popleft()
        if not self.route and not self.reached_surface:
            self.previous_room, self.room = self.room, self.target_room
            self._plan(field)
        return event


def build() -> tuple[list[Floor], d.Player, Juggernaut]:
    field = _make_field()
    floors = []
    for index in range(FLOOR_COUNT):
        top = index * FLOOR_STRIDE
        floor_terrain = [row.copy() for row in field[top:top + FIELD_HEIGHT]]
        up_stairs = [(x + dx, 0) for x in OPENINGS[index] for dx in (0, 1)] if index else []
        down_stairs = [
            (x + dx, FLOOR_STRIDE) for x in OPENINGS[index + 1] for dx in (0, 1)
        ] if index + 1 < FLOOR_COUNT else []
        for x, y in up_stairs:
            floor_terrain[y][x] = d.CHAR_STAIRS_UP
        for x, y in down_stairs:
            floor_terrain[y][x] = d.CHAR_STAIRS_DOWN
        floors.append(Floor(
            field=floor_terrain, entities=[], seen=[[0] * FIELD_WIDTH for _ in floor_terrain],
            up=START_PLAYER if index == 0 else up_stairs[0],
            down=down_stairs[0] if down_stairs else (0, 0),
            island=None, up_stairs=up_stairs, down_stairs=down_stairs,
        ))
    base_x, base_y = place_bridgehead(floors[0], START_PLAYER)
    player = d.Player(*START_PLAYER, 1, d.LP_INIT)
    player.stack_knight_levels = True
    iris = d.PartyMember(*START_PLAYER, d.MEMBER_IRIS_V3, origin_floor=0)
    mason = d.PartyMember(*START_PLAYER, d.MEMBER_MASON, origin_floor=0)
    player.iris = iris
    player.members.extend((iris, mason))
    for member in player.members:
        player.joined_members.add(member.role)
        player.seen_members.add(member.role)
        player.known_member_floors[member.role] = 1
    juggernaut = Juggernaut(terrain(floors))
    for index in range(d.STAGE9_INITIAL_KNIGHTS):
        _place_knight(floors, player, juggernaut, index % len(floors))
    scattered = dict(zip(stage7._shuffled(range(1, FLOOR_COUNT)), d.STAGE9_SCATTERED_ROSTER))
    extra_amoebas = Counter(rand.randrange(FLOOR_COUNT) for _ in range(d.STAGE9_EXTRA_RARE_AMOEBAS))
    for index, (floor, roster) in enumerate(zip(floors, d.STAGE9_ROSTER, strict=True)):
        avoid = {point for point, _ in glyphs(juggernaut, index)}
        if index == 0:
            avoid.update(player_spawn_exclusion(START_PLAYER))
            avoid.update(((base_x, base_y), (base_x + 1, base_y)))
        for fairy in d.FAIRY_TRIBES:
            if fairy.char == "l":
                continue
            count = d.STAGE9_PEGASI_PER_FLOOR if fairy.char == d.CHAR_PEGASUS else 1
            for _ in range(count):
                _spawn(floor.entities, floor.field, fairy.char, avoid, floor_index=index)
        floor_roster = [*roster, scattered[index]] if index in scattered else roster
        if extra_amoebas[index]:
            floor_roster = [*floor_roster, ("A", extra_amoebas[index], 1)]
        for char, count, empowered in floor_roster:
            for _ in range(count):
                if spawn_monster(floor, index, char, empowered, avoid) is None:
                    break
        stage56.initialize_monster_barriers(floor)
        for rank, count in enumerate(d.STAGE9_HURLHORNS[index], 2):
            if count:
                stage7._place_hurlhorns(floor, count, avoid, axis=(1, 0), rank=rank)
    return floors, player, juggernaut


def spawn_monster(
    floor: Floor, index: int, char: str, rank: int, avoid: set[Point],
) -> Point | None:
    if char == "h":
        count = len(floor.entities)
        stage7._place_hurlhorns(floor, 1, avoid, axis=(1, 0), rank=rank)
        if len(floor.entities) == count:
            return None
        monster = floor.entities[-1]
        return monster.x, monster.y

    if char not in d.STAGE9_SOLO_MONSTERS and not (index == 0 and char == "a"):
        point = _party_spawn_point(floor, char, avoid)
        if point is not None:
            floor.entities.append(d.Monster(*point, d.CHAR_TO_MONSTER_TRIBE[char], rank))
            return point
    if _has_spawn_position(floor.entities, floor.field, avoid, floor.island):
        return _spawn(floor.entities, floor.field, char, avoid, floor.island, index, rank)
    return None


def _party_spawn_point(floor: Floor, char: str, avoid: set[Point]) -> Point | None:
    monsters = stage56.monster_positions(floor.entities)
    if not any(monster.tribe.char == char for monster in monsters.values()):
        return None
    if rand.randrange(100) >= d.STAGE9_PARTY_JOIN_PERCENT:
        return None
    open_points = set(stage56._open_points(floor)) - avoid
    candidates = []
    directions = DIAGONALS if char == "k" else ((0, -1), (0, 1))
    limit = d.STAGE9_MARKSMAN_PARTY_LIMIT if char == "k" else d.STAGE9_PARTY_LIMIT
    for (x, y), monster in monsters.items():
        if monster.tribe.char != char:
            continue
        party = stage56.monster_party_entities(
            floor.entities, monster, positions=monsters, stage9_parties=True,
            directions=directions,
        )
        if len(party) >= limit:
            continue
        for dx, dy in directions:
            px, py = x + dx, y + dy
            if (px, py) not in open_points:
                continue
            if len(party) == 2 and not any(
                (member.x, member.y) == (x - dx, y - dy) for member in party
            ):
                continue
            neighbors = {
                (px + nx, py + ny)
                for nx, ny in (*DIRECTIONS, *directions)
            } - {(x, y)}
            if neighbors.isdisjoint(monsters):
                candidates.append((px, py))
    return rand.choice(sorted(candidates)) if candidates else None


def spawn_knight(
    floors: list[Floor], player: d.Player, juggernaut: Juggernaut, turn: int,
) -> None:
    number, remainder = divmod(turn, d.STAGE9_KNIGHT_SPAWN_INTERVAL)
    if remainder or number < 1 or d.STAGE9_INITIAL_KNIGHTS + number > d.STAGE9_TOTAL_KNIGHTS:
        return
    _place_knight(floors, player, juggernaut, rand.randrange(len(floors)))


def _place_knight(
    floors: list[Floor], player: d.Player, juggernaut: Juggernaut, index: int,
) -> None:
    floor = floors[index]
    occupied = {(entity.x, entity.y) for entity in floor.entities}
    occupied.update(point for point, _ in glyphs(juggernaut, index))
    if player.current_floor == index:
        occupied.add((player.x, player.y))
        occupied.update((member.x, member.y) for member in player.members)
    knight_rooms = {
        tile_at((entity.x, entity.y)) for entity in floor.entities
        if isinstance(entity, d.PartyMember) and entity.role == d.MEMBER_KNIGHT
    }
    bridgehead = (floor.bridgehead or START_PLAYER) if index == 0 else None
    open_cells = [
        (x, y) for y in range(1, FLOOR_STRIDE)
        for x, cell in enumerate(floor.field[y])
        if cell == CHAR_FLOOR and (x, y) not in occupied
        and (
            bridgehead is None
            or abs(x - bridgehead[0]) + abs(y - bridgehead[1]) >= d.STAGE9_KNIGHT_BASE_DISTANCE
        )
        and not _room_boundary((x, y))
    ]
    candidates = [point for point in open_cells if tile_at(point) not in knight_rooms]
    if not candidates:
        candidates = open_cells
    if not candidates:
        return
    x, y = rand.choice(candidates)
    floor.entities.append(d.PartyMember(x, y, d.MEMBER_KNIGHT, origin_floor=index))


def glyphs(juggernaut: Juggernaut, floor: int) -> tuple[tuple[Point, str], ...]:
    top = floor * FLOOR_STRIDE
    return tuple(
        ((x, y - top), glyph)
        for (x, y), glyph in zip(_juggernaut_cells(juggernaut.position), "NNNN")
        if top <= y < top + FIELD_HEIGHT
    )


# The way the Juggernaut faces, by the step it takes next.
FACINGS = {(0, 1): "down", (0, -1): "up", (-1, 0): "left", (1, 0): "right"}


def facing(juggernaut: Juggernaut) -> str:
    """The way the Juggernaut faces: toward its next step, also while it
    breaks the wall in that step's way; up (toward the surface) when it has
    none."""
    if not juggernaut.route:
        return "up"
    (nx, ny), (x, y) = juggernaut.route[0], juggernaut.position
    return FACINGS.get(((nx > x) - (nx < x), (ny > y) - (ny < y)), "up")


def body(juggernaut: Juggernaut, floor: int) -> tuple[Point, str] | None:
    """The upper left cell of the Juggernaut's 2x2 in `floor`'s rows (above
    or below them when only part of it is on the floor) and the way it
    faces, or None when none of it is on `floor`."""
    if not glyphs(juggernaut, floor):
        return None
    x, y = juggernaut.position
    return (x, y - floor * FLOOR_STRIDE), facing(juggernaut)


def respawn_destination(
    floor: Floor, index: int, juggernaut: Juggernaut, checkpoint: Point, repeated: bool,
) -> Point:
    body = {point for point, _ in glyphs(juggernaut, index)}
    if not repeated and checkpoint not in body:
        return checkpoint
    candidates = [point for point in stage56._open_points(floor) if point not in body and point != checkpoint]
    return rand.choice(candidates) if candidates else checkpoint


def rooms_in_fov(visible: list[list[int]]) -> set[Point]:
    return {
        tile_at((x, y))
        for y in range(1, FLOOR_STRIDE)
        for x in range(d.FIELD_X_MARGIN + 1, FIELD_WIDTH - d.FIELD_X_MARGIN - 1)
        if visible[y][x] and not _room_boundary((x, y))
    }


def route_on_floor(
    juggernaut: Juggernaut, floor: int, field: list[list[str]],
    seen_rooms: dict[int, set[Point]],
) -> tuple[Point, ...]:
    if not seen_rooms.get(floor) or floor > floor_index(juggernaut.position):
        return ()

    def room_seen(point: Point, index: int) -> bool:
        x, y = point
        local_y = y - index * FLOOR_STRIDE
        # A shared boundary row belongs to the adjoining room on each view.
        room_y = max(1, min(FLOOR_STRIDE - 1, local_y))
        return tile_at((x, room_y)) in seen_rooms.get(index, ())

    if not room_seen(juggernaut.position, floor_index(juggernaut.position)):
        return ()
    forecast = copy(juggernaut)
    forecast.route = juggernaut.route.copy()
    forecast.breaking = juggernaut.breaking.copy()
    terrain = [row.copy() for row in field]
    top = floor * FLOOR_STRIDE
    points = []
    while not forecast.reached_surface:
        before = forecast.position
        forecast.advance(terrain, forecast.next_turn)
        x, y = forecast.position
        if y < top or not room_seen(forecast.position, floor_index(forecast.position)):
            break
        local_y = y - top
        if (forecast.position != before and local_y < FIELD_HEIGHT
                and room_seen(forecast.position, floor)):
            points.append((x, local_y))
        if not forecast.route:
            break
    return tuple(points)
