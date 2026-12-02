"""Stage 7 trial map generation.

Floors are stacked north to south, and the row between two floors is shared:
the upper floor's south edge and the lower floor's north edge are the same
cells, always in the same state. Each cell is a wall or a stair (down on the
upper floor, up on the lower one). Entering a stair from one floor moves the
player to the other floor at the same column, so the player's y changes
between the two edges. A sword opens a wall cell of that row as a stair.

The maze is one room graph over all floors: TILE_NUM_Y rows per floor stacked
into one tall grid. A spanning tree over it is opened first, then a few extra
corridors make loops. Graph edges that cross a floor seam open as stairs.
"""

from typing import Optional

from . import defs as d
from .arlq import GameConfig, create_field
from .stage_maze import _add_long_loop_edges
from .stage_types import Floor
from .utils import rand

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


def build(config: Optional[GameConfig] = None) -> tuple[list[Floor], d.Player]:
    config = config or GameConfig()
    floors = []
    start = None
    for index in range(d.STAGE7_FLOORS):
        field, floor_cell = _empty_floor_field(config)
        if index == 0:
            start = floor_cell
        floors.append(Floor(
            field=field,
            entities=[],
            seen=[[0] * len(field[0]) for _ in field],
            up=start if index == 0 else _NO_STAIR,
            down=_NO_STAIR,
            island=None,
        ))

    rooms = {(x, y) for y in range(d.TILE_NUM_Y * d.STAGE7_FLOORS)
             for x in range(d.TILE_NUM_X)}
    edges = _spanning_tree(rooms)
    _add_long_loop_edges(edges, rooms, d.STAGE7_EXTRA_CORRIDORS)
    for edge in edges:
        _open_edge(floors, edge, config)

    player = d.Player(start[0], start[1], 1, d.LP_INIT)
    # Trial only: start with a sword so the edge walls can be opened.
    d.take_monster_item(player, d.ITEM_SWORD_X1_5, "c",
                        sword_uses=d.STAGE7_TRIAL_SWORD_USES)
    return floors, player
