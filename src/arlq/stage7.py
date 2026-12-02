"""Stage 7 trial map generation.

Floors are stacked north to south, and the row between two floors is shared:
the upper floor's south edge and the lower floor's north edge are the same
cells, always in the same state. Each cell is a wall until a sword breaks it,
which opens it as a stair on both floors (down on the upper floor, up on the
lower one). Entering it from one floor moves the player to the other floor
at the same column, so the player's y changes between the two edges.
"""

from typing import Optional

from . import defs as d
from .arlq import GameConfig
from .stage_maze import generate_floor_field
from .stage_types import Floor

# Never reachable: the margin corner. Stage 7 floors have no fixed stairs, and
# this keeps the legacy single-stair fallback from treating any cell as one.
_NO_STAIR: d.Point = (0, 0)


def south_edge_y(current: Floor) -> int:
    return len(current.field) - 1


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
    upper_point = (x, south_edge_y(upper))
    lower_point = (x, 0)
    if upper_point in upper.down_stairs:
        return False
    upper.field[upper_point[1]][x] = d.CHAR_STAIRS_DOWN
    lower.field[0][x] = d.CHAR_STAIRS_UP
    upper.broken_walls.add(upper_point)
    lower.broken_walls.add(lower_point)
    # Appended together, so the transition code pairs them by index.
    upper.down_stairs.append(upper_point)
    lower.up_stairs.append(lower_point)
    if upper.seen[upper_point[1]][x] or lower.seen[0][x]:
        upper.seen[upper_point[1]][x] = lower.seen[0][x] = 1
    upper.update_outer_wall_decor()
    lower.update_outer_wall_decor()
    return True


def build(config: Optional[GameConfig] = None) -> tuple[list[Floor], d.Player]:
    config = config or GameConfig()
    floors = []
    start = None
    for index in range(d.STAGE7_FLOORS):
        field, up, _down, _isolated, _filled, components, _split = generate_floor_field(
            None, None, config.corridor_h_width, config.corridor_v_width, 0, 0,
        )
        if index == 0:
            start = up
        floors.append(Floor(
            field=field,
            entities=[],
            seen=[[0] * len(field[0]) for _ in field],
            up=start if index == 0 else _NO_STAIR,
            down=_NO_STAIR,
            island=None,
            room_components=components,
        ))

    player = d.Player(start[0], start[1], 1, d.LP_INIT)
    # Trial only: start with a sword so the edge walls can be opened.
    d.take_monster_item(player, d.ITEM_SWORD_X1_5, "c",
                        sword_uses=d.STAGE7_TRIAL_SWORD_USES)
    return floors, player
