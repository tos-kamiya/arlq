"""Stage 7 trial map generation.

Floors are stacked north to south, and the row between two floors is shared:
the upper floor's south edge and the lower floor's north edge are the same
cells, always in the same state. Each cell is a wall or a stair (down on the
upper floor, up on the lower one). Entering a stair from one floor moves the
player to the other floor at the same column, so the player's y changes
between the two edges; stepping sideways along the row does not, and pushing
out past the edge from a stair crosses back to the other floor's side. A sword
opens a wall cell of that row as a stair.

The maze is one room graph over all floors: TILE_NUM_Y rows per floor stacked
into one tall grid. A spanning tree over it is opened first, then a few extra
corridors make loops. Graph edges that cross a floor seam open as stairs.
"""

from collections.abc import Iterable
from typing import Optional

from . import defs as d
from . import stage56
from .arlq import GameConfig, create_field
from .bridgehead import in_bridgehead, place_bridgehead
from .i18n import trp
from .stage6 import _candidate_near_bridgehead, _place_party, tile_at
from .stage_maze import _add_long_loop_edges
from .stage_types import Floor
from .stage_world import _add_wall_spurs
from .utils import player_spawn_exclusion, rand

# Never reachable: the margin corner. Stage 7 floors have no fixed stairs, and
# this keeps the legacy single-stair fallback from treating any cell as one.
_NO_STAIR: d.Point = (0, 0)


def south_edge_y(current: Floor) -> int:
    return len(current.field) - 1


def _link_seam(upper: Floor, lower: Floor, x: int) -> d.Point:
    """Make column x of the shared row a stair on both floors."""
    upper_point = (x, south_edge_y(upper))
    upper.field[upper_point[1]][x] = d.CHAR_STAIRS_DOWN
    lower.field[0][x] = d.CHAR_STAIRS_UP
    # Appended together, so the transition code pairs them by index.
    upper.down_stairs.append(upper_point)
    lower.up_stairs.append((x, 0))
    if upper.seen[upper_point[1]][x] or lower.seen[0][x]:
        upper.seen[upper_point[1]][x] = lower.seen[0][x] = 1
    return upper_point


def pushes_across_seam(current: Floor, point: d.Point, direction: d.Point) -> bool:
    """Whether a step from a seam stair pushes out past the floor's edge: north
    from an up stair or south from a down stair, onto the other floor's side."""
    x, y = point
    cell = current.field[y][x]
    return ((cell == d.CHAR_STAIRS_UP and y == 0 and direction[1] < 0)
            or (cell == d.CHAR_STAIRS_DOWN and y == south_edge_y(current)
                and direction[1] > 0))


def open_seam(floors: list[Floor], floor_index: int, point: d.Point) -> bool:
    """Turn a broken edge wall into the shared stair on both floors."""
    x, y = point
    current = floors[floor_index]
    if y == south_edge_y(current) and floor_index + 1 < len(floors):
        upper, lower = current, floors[floor_index + 1]
    elif y == 0 and floor_index > 0:
        upper, lower = floors[floor_index - 1], current
    else:
        return False
    if (x, south_edge_y(upper)) in upper.down_stairs:
        return False
    upper.broken_walls.add(_link_seam(upper, lower, x))
    lower.broken_walls.add((x, 0))
    upper.update_outer_wall_decor()
    lower.update_outer_wall_decor()
    return True


def _spanning_tree(rooms: set[d.Point]) -> list[tuple[d.Point, d.Point]]:
    """Random-growth spanning tree over a grid of rooms, as in stage_maze."""
    connected = {rand.choice(sorted(rooms))}
    edges = []
    while connected != rooms:
        options = [
            (room, neighbor)
            for room in sorted(connected)
            for neighbor in (
                (room[0] - 1, room[1]),
                (room[0] + 1, room[1]),
                (room[0], room[1] - 1),
                (room[0], room[1] + 1),
            )
            if neighbor in rooms - connected
        ]
        edge = rand.choice(options)
        edges.append(edge)
        connected.add(edge[1])
    return edges


def _empty_floor_field(config: GameConfig) -> tuple[list[list[str]], d.Point]:
    """A floor with every room walled off; returns it and one floor cell."""
    field, start, _ = create_field(
        config.corridor_h_width, config.corridor_v_width, d.CHAR_WALL
    )
    for ty in range(d.TILE_NUM_Y):
        for tx in range(1, d.TILE_NUM_X):
            x = d.FIELD_X_MARGIN + tx * (d.TILE_WIDTH + 1)
            for y in range(ty * (d.TILE_HEIGHT + 1) + 1, (ty + 1) * (d.TILE_HEIGHT + 1)):
                field[y][x] = d.CHAR_WALL
    for ty in range(1, d.TILE_NUM_Y):
        y = ty * (d.TILE_HEIGHT + 1)
        for x in range(d.FIELD_X_MARGIN + 1, d.FIELD_X_MARGIN + d.TILE_NUM_X * (d.TILE_WIDTH + 1)):
            if (x - d.FIELD_X_MARGIN) % (d.TILE_WIDTH + 1):
                field[y][x] = d.CHAR_WALL
    return field, start


def _fill_rooms(floors: list[Floor], rooms: set[d.Point]) -> None:
    """Fill random rooms while keeping the remaining room graph connected."""
    for floor_index, count in ((4, 1), (5, 2)):
        candidates = _shuffled([(x, floor_index * d.TILE_NUM_Y + y)
                                for y in range(d.TILE_NUM_Y) for x in range(d.TILE_NUM_X)])
        filled = 0
        for room in candidates:
            remaining = rooms - {room}
            reached = {next(iter(remaining))}
            pending = list(reached)
            while pending:
                x, y = pending.pop()
                for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if neighbor in remaining and neighbor not in reached:
                        reached.add(neighbor)
                        pending.append(neighbor)
            if reached != remaining:
                continue
            rooms.remove(room)
            tx, gy = room
            ty = gy % d.TILE_NUM_Y
            field = floors[floor_index].field
            for y in range(ty * (d.TILE_HEIGHT + 1) + 1, (ty + 1) * (d.TILE_HEIGHT + 1)):
                for x in range(d.FIELD_X_MARGIN + tx * (d.TILE_WIDTH + 1) + 1,
                               d.FIELD_X_MARGIN + (tx + 1) * (d.TILE_WIDTH + 1)):
                    field[y][x] = d.CHAR_WALL
            filled += 1
            if filled == count:
                break


def _open_edge(floors: list[Floor], edge: tuple[d.Point, d.Point], config: GameConfig) -> None:
    (x1, gy1), (x2, gy2) = sorted(edge)
    if gy1 == gy2:
        field = floors[gy1 // d.TILE_NUM_Y].field
        ty = gy1 % d.TILE_NUM_Y
        x = d.FIELD_X_MARGIN + x2 * (d.TILE_WIDTH + 1)
        offset = rand.randrange(d.TILE_HEIGHT + 1 - config.corridor_h_width) + 1
        for y in range(ty * (d.TILE_HEIGHT + 1) + offset,
                       ty * (d.TILE_HEIGHT + 1) + offset + config.corridor_h_width):
            field[y][x] = d.CHAR_FLOOR
        return
    offset = rand.randrange(d.TILE_WIDTH + 1 - config.corridor_v_width) + 1
    columns = range(d.FIELD_X_MARGIN + x1 * (d.TILE_WIDTH + 1) + offset,
                    d.FIELD_X_MARGIN + x1 * (d.TILE_WIDTH + 1) + offset + config.corridor_v_width)
    floor_index, ty = divmod(gy2, d.TILE_NUM_Y)
    if ty:
        field = floors[floor_index].field
        for x in columns:
            field[ty * (d.TILE_HEIGHT + 1)][x] = d.CHAR_FLOOR
        return
    # The edge crosses the seam between two floors: open it as stairs, and
    # clear the room corners next to it so the stairs can be reached.
    upper, lower = floors[floor_index - 1], floors[floor_index]
    for x in columns:
        _link_seam(upper, lower, x)
        upper.field[south_edge_y(upper) - 1][x] = d.CHAR_FLOOR
        lower.field[1][x] = d.CHAR_FLOOR


def _room_distances(
    start: d.Point, neighbors: dict[d.Point, set[d.Point]], *, same_floor: bool = False,
) -> dict[d.Point, int]:
    distances = {start: 0}
    pending = [start]
    for room in pending:
        for neighbor in neighbors[room]:
            if neighbor in distances:
                continue
            if same_floor and neighbor[1] // d.TILE_NUM_Y != start[1] // d.TILE_NUM_Y:
                continue
            distances[neighbor] = distances[room] + 1
            pending.append(neighbor)
    return distances


def _place_hidden_passages(
    floors: list[Floor], neighbors: dict[d.Point, set[d.Point]],
) -> bool:
    """Join two same-floor components with the longest available room detour."""
    placed = False
    for index, current in enumerate(floors):
        rooms = {room for room in neighbors if room[1] // d.TILE_NUM_Y == index}
        first = _room_distances(min(rooms), neighbors, same_floor=True)
        other_rooms = rooms.difference(first)
        if (not other_rooms
                or _room_distances(min(other_rooms), neighbors, same_floor=True).keys()
                != other_rooms):
            continue

        candidates = []
        for left in sorted(rooms):
            tx, gy = left
            right = (tx + 1, gy)
            if right not in rooms or (left in first) == (right in first):
                continue
            x = d.FIELD_X_MARGIN + (tx + 1) * (d.TILE_WIDTH + 1)
            top = (gy % d.TILE_NUM_Y) * (d.TILE_HEIGHT + 1) + 1
            rows = sorted(range(top, top + d.TILE_HEIGHT),
                          key=lambda y: abs(y - (top + d.TILE_HEIGHT // 2)))
            for y in rows:
                row = current.field[y]
                if row[x] == d.CHAR_WALL and row[x - 1] == row[x + 1] == d.CHAR_FLOOR:
                    candidates.append((_room_distances(left, neighbors)[right], (x, y)))
                    break
        if candidates:
            _, (x, y) = max(candidates, key=lambda candidate: candidate[0])
            current.field[y][x] = d.CHAR_HIDDEN_D_GATE
            placed = True
    return placed


def _build_maze(
    config: GameConfig,
) -> tuple[list[Floor], d.Point, dict[d.Point, set[d.Point]]]:
    floors = []
    start = _NO_STAIR
    for index in range(d.STAGE7_FLOORS):
        field, floor_cell = _empty_floor_field(config)
        if index == 0:
            start = floor_cell
        floors.append(Floor(
            field=field,
            entities=[],
            seen=[[0] * len(field[0]) for _ in field],
            up=floor_cell if index == 0 else _NO_STAIR,
            down=_NO_STAIR,
            island=None,
        ))

    rooms = {(x, y) for y in range(d.TILE_NUM_Y * d.STAGE7_FLOORS)
             for x in range(d.TILE_NUM_X)}
    _fill_rooms(floors, rooms)
    edges = _spanning_tree(rooms)
    _add_long_loop_edges(edges, rooms, d.STAGE7_EXTRA_CORRIDORS)
    neighbors: dict[d.Point, set[d.Point]] = {room: set() for room in rooms}
    for left, right in edges:
        _open_edge(floors, (left, right), config)
        neighbors[left].add(right)
        neighbors[right].add(left)

    for current in floors[3:]:
        _add_wall_spurs(current.field, _NO_STAIR, _NO_STAIR, None, set())

    return floors, start, neighbors


def build(config: Optional[GameConfig] = None) -> tuple[list[Floor], d.Player]:
    config = config or GameConfig()
    while True:
        floors, start, neighbors = _build_maze(config)
        if _place_hidden_passages(floors, neighbors):
            break

    home = floors[0]
    bx, by = place_bridgehead(home, start)
    home.up = start = (bx, by)
    home.monster_spawn_blocked_rooms.add(tile_at(start))
    player = d.Player(start[0], start[1], 1, d.LP_INIT)
    player.rescue_stage = True
    player.stage6_candidates = True
    player.core_shards_needed = d.STAGE7_CORE_SHARDS

    _place_core_shards(floors, start)

    iris = d.PartyMember(*start, d.MEMBER_IRIS_V2, origin_floor=0)
    player.iris = iris
    player.members.append(iris)
    player.joined_members.add(iris.role)
    player.seen_members.add(iris.role)
    player.known_member_floors[iris.role] = 1
    for role in (d.MEMBER_DUNGEON_EXPLORER, d.MEMBER_YAWNING_CAT, d.MEMBER_ROGUE):
        point = _candidate_near_bridgehead(home, start, avoid_neighbors=True)
        home.entities.append(d.PartyMember(*point, role, origin_floor=0))

    scattered: list[list[tuple[str, int]]] = [[] for _ in floors]
    floor_order = _shuffled(range(1, len(floors)))
    for turn, variant in enumerate(_shuffled(d.STAGE7_SCATTERED_MONSTERS)):
        scattered[floor_order[turn % len(floor_order)]].append(variant)
    for index, (current, parties) in enumerate(zip(floors, d.STAGE7_PARTIES)):
        avoid = player_spawn_exclusion(start) if index == 0 else set()
        rosters = [*parties, *([(("c", 1),)] * d.STAGE7_SWORD_CARRIERS_PER_FLOOR)]
        rosters += [(variant,) for variant in scattered[index]]
        if index:
            rosters = [_maybe_pair(roster) for roster in rosters]
        for roster in rosters:
            diagonal = len(roster) == 2 and roster[0][0] in d.STAGE7_DIAGONAL_PAIR_CHARS
            _place_party(current, list(roster[:1] if diagonal else roster),
                         avoid=avoid, respect_spawn_blocks=True)
            if diagonal:
                _place_diagonal_twin(current, current.entities[-1], avoid)
        marksmen = sum(isinstance(e, d.Monster) and e.tribe.char == "k"
                       for e in current.entities)
        if marksmen <= d.STAGE7_MARKSMAN_EXTRA_THRESHOLD:
            _place_party(current, [("k", 1)], avoid=avoid, respect_spawn_blocks=True,
                         required=False)
        stage56.initialize_monster_barriers(current)
        _place_hurlhorns(current, d.STAGE7_HURLHORNS_PER_FLOOR, avoid)
    return floors, player


def _iris_home_point(home: Floor, player_point: Optional[d.Point] = None) -> d.Point:
    bridgehead = home.bridgehead
    assert bridgehead is not None
    points = [point for point in stage56._open_points(home)
              if not in_bridgehead(home, point) and point != player_point]
    same_room = [point for point in points if tile_at(point) == tile_at(bridgehead)]
    separated = [point for point in same_room
                 if max(abs(point[0] - bridgehead[0]), abs(point[1] - bridgehead[1])) > 1]
    if separated or same_room:
        return rand.choice(separated or same_room)
    if points:
        return min(points, key=lambda p: (abs(p[0] - bridgehead[0])
                                         + abs(p[1] - bridgehead[1]), p))
    raise RuntimeError("no space for Iris near the bridgehead")


def return_waiting_iris(floors: list[Floor], player: d.Player, player_floor: int) -> None:
    iris = player.iris
    if iris is None or iris in player.members:
        return
    current = next((floor for floor in floors if iris in floor.entities), None)
    if current is None:
        return
    current.entities.remove(iris)
    try:
        point = _iris_home_point(floors[0], (player.x, player.y) if player_floor == 0 else None)
    except RuntimeError:
        current.entities.append(iris)
        return
    iris.x, iris.y = point
    iris.origin_floor = 0
    player.known_member_floors[iris.role] = 1
    floors[0].entities.append(iris)


def _place_core_shards(floors: list[Floor], bridgehead: d.Point) -> None:
    """Each shard goes to a fully random floor, away from the bridgehead and,
    where the floor allows, from the other shards on it."""
    def far(a: d.Point, b: d.Point, distance: int) -> bool:
        return abs(a[0] - b[0]) + abs(a[1] - b[1]) >= distance

    for _ in range(d.STAGE7_CORE_SHARDS):
        index = rand.randrange(len(floors))
        current = floors[index]
        candidates = [
            point for point in stage56._open_points(current)
            if index or (far(point, bridgehead, d.STAGE7_SHARD_BRIDGEHEAD_DISTANCE)
                         and tile_at(point) not in current.monster_spawn_blocked_rooms)
        ]
        shards = [(e.x, e.y) for e in current.entities if isinstance(e, d.CoreShard)]
        spaced = [point for point in candidates
                  if all(far(point, shard, d.STAGE7_SHARD_SPACING) for shard in shards)]
        if not spaced:
            # Crowded floor: the farthest cells from the shards already there.
            best = max(min(abs(p[0] - s[0]) + abs(p[1] - s[1]) for s in shards)
                       for p in candidates)
            spaced = [point for point in candidates
                      if min(abs(point[0] - s[0]) + abs(point[1] - s[1])
                             for s in shards) == best]
        current.entities.append(d.CoreShard(*rand.choice(spaced)))


def collect_core_shard(current: Floor, player: d.Player, shard: d.CoreShard) -> str:
    current.entities.remove(shard)
    player.core_shards += 1
    player.core_shards_since_escape += 1
    if player.core_shards >= player.core_shards_needed:
        return trp("-- You collected every Dungeon Core shard!", 9)
    return trp("-- You picked up a Dungeon Core shard ({n}/{total}).", 7).format(
        n=player.core_shards, total=player.core_shards_needed)


_CARDINALS: tuple[d.Point, ...] = ((0, -1), (1, 0), (0, 1), (-1, 0))
# A thrown player flies over these; anything else ends the flight before it.
_HURL_FLIGHT_CELLS = (d.CHAR_FLOOR, d.CHAR_CALTROP, d.CHAR_BARRIER, d.CHAR_COLLAPSE)


def hurl_path(
    current: Floor,
    start: d.Point,
    direction: d.Point,
    extra_blockers: Iterable[d.Point] = (),
) -> list[d.Point]:
    """Cells a Hurlhorn's throw carries the player over from start, in order;
    the last is the landing cell. Walls, barricades, doors, stairs, bridgeheads,
    the map edge and other characters stop the flight. Caltrops, barriers,
    collapse pits and shards are flown over."""
    blockers = {(e.x, e.y) for e in current.entities
                if isinstance(e, (d.Monster, d.Fairy, d.PartyMember))}
    blockers.update(extra_blockers)
    field = current.field
    path = []
    x, y = start
    while True:
        x, y = x + direction[0], y + direction[1]
        if (not (0 <= y < len(field) and 0 <= x < len(field[y]))
                or field[y][x] not in _HURL_FLIGHT_CELLS or (x, y) in blockers
                or in_bridgehead(current, (x, y))):
            return path
        path.append((x, y))


def hurlhorn_throw(
    current: Floor,
    player: d.Player,
    previous: d.Point,
    extra_blockers: Iterable[d.Point] = (),
) -> Optional[tuple[d.Monster, list[d.Point]]]:
    """The lone Hurlhorn the player just stepped into, too strong for the
    player to defeat, with the flight on past it in the step's direction.
    The path is empty when the cell beyond the Hurlhorn is blocked."""
    hurlhorn = next(
        (e for e in current.entities
         if isinstance(e, d.Monster) and e.active and e.tribe.char == "h"
         and (e.x, e.y) == (player.x, player.y)),
        None,
    )
    if (hurlhorn is None or (player.x, player.y) == previous
            or stage56.monster_party(current, hurlhorn) != [hurlhorn]
            or d.current_player_attack(player) >= d.monster_level(hurlhorn)):
        return None
    dx, dy = player.x - previous[0], player.y - previous[1]
    direction = ((dx > 0) - (dx < 0), (dy > 0) - (dy < 0))
    return hurlhorn, hurl_path(current, (player.x, player.y), direction, extra_blockers)


def _hurlhorn_flights(current: Floor, point: d.Point, axis: d.Point) -> list[list[d.Point]]:
    """Find throws for a player approaching from either end of the axis."""
    flights = []
    for sign in (-1, 1):
        dx, dy = axis[0] * sign, axis[1] * sign
        x, y = point[0] - dx, point[1] - dy
        if (
            0 <= y < len(current.field)
            and 0 <= x < len(current.field[y])
            and current.field[y][x] == d.CHAR_FLOOR
        ):
            flights.append(hurl_path(current, point, (dx, dy)))
    return flights


def _place_hurlhorns(
    current: Floor, count: int, avoid: set[d.Point], *, axis: d.Point = (0, 1), rank: int = 2,
) -> None:
    """Place lone Hurlhorns off existing flight paths, preferring long throws along the axis."""
    for _ in range(count):
        monsters = {(e.x, e.y) for e in current.entities if isinstance(e, d.Monster)}
        flown = {point for e in current.entities
                 if isinstance(e, d.Monster) and e.tribe.char == "h"
                 for flight in _hurlhorn_flights(current, (e.x, e.y), axis)
                 for point in flight}
        candidates = [
            point for point in stage56._open_points(current)
            if point not in avoid and point not in flown
            and tile_at(point) not in current.monster_spawn_blocked_rooms
            and all((point[0] + dx, point[1] + dy) not in monsters
                    for dx, dy in _CARDINALS)
        ]
        if not candidates:
            return
        reach = {point: max(map(len, _hurlhorn_flights(current, point, axis)), default=0)
                 for point in candidates}
        good = [point for point in candidates
                if reach[point] >= d.STAGE7_HURLHORN_MIN_FLIGHT]
        if good:
            x, y = rand.choice(sorted(good))
        else:
            x, y = max(sorted(candidates), key=lambda point: reach[point])
        current.entities.append(d.Monster(x, y, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=rank))


def _shuffled(items):
    remaining = list(items)
    return [remaining.pop(rand.randrange(len(remaining))) for _ in range(len(remaining))]


def _maybe_pair(roster):
    """Turn a lone monster into a pair of itself at STAGE7_PAIR_PERCENT.
    Buffalo, Golem and special-effect monsters (including V') stay alone."""
    if len(roster) != 1 or roster[0][0] in ("B", "g"):
        return roster
    char, rank = roster[0]
    if stage56.special_monster(d.Monster(0, 0, d.CHAR_TO_MONSTER_TRIBE[char], rank)):
        return roster
    return roster * 2 if rand.randrange(100) < d.STAGE7_PAIR_PERCENT else roster


def _place_diagonal_twin(current: Floor, first: d.Monster, avoid: set[d.Point]) -> None:
    """Put a copy of `first` on a free cell at one of its four diagonals,
    with no monster beside it (so it joins no party). Stay single if none."""
    open_points = set(stage56._open_points(current))
    monsters = {(e.x, e.y) for e in current.entities if isinstance(e, d.Monster)}
    candidates = [
        (first.x + dx, first.y + dy)
        for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1))
        if (first.x + dx, first.y + dy) in open_points
        and (first.x + dx, first.y + dy) not in avoid
        and tile_at((first.x + dx, first.y + dy)) not in current.monster_spawn_blocked_rooms
        and all((first.x + dx + nx, first.y + dy + ny) not in monsters
                for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)))
    ]
    if candidates:
        current.entities.append(
            d.Monster(*rand.choice(candidates), first.tribe, first.empowered))


def emergency_escape(
    floors: list[Floor], player: d.Player, floor: list[int], checkpoint: list[d.Point],
) -> Optional[str]:
    """Iris.v2's last resort once LP is gone and her rations are used up:
    take the player and her back to the bridgehead, as a normal return.

    Returns None when she does not cast it, "escaped" when she does, and
    "dismissed" when she does but no shard was found since the game started
    or her previous escape: back at the bridgehead, the search mission is
    then called off.
    """
    if player.lp > 0:
        return None
    iris = next((member for member in player.members
                 if member.role == d.MEMBER_IRIS_V2 and member.escapes > 0), None)
    if iris is None or floors[0].bridgehead is None:
        return None
    iris.escapes -= 1
    dismissed = player.core_shards_needed and not player.core_shards_since_escape
    player.core_shards_since_escape = 0
    floor[0] = 0
    player.current_floor = 0
    player.x, player.y = floors[0].bridgehead
    for member in player.members:
        member.x, member.y = player.x, player.y
    checkpoint[0] = (player.x, player.y)
    player.lp = max(player.lp, d.BRIDGEHEAD_RECOVERY_LP)
    iris.refill_supplies()
    return "dismissed" if dismissed else "escaped"
