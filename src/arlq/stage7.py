"""Stage 7 trial map generation.

Floors are stacked north to south. Every floor's south edge is wall, and just
beyond that wall lie the next floor's north-edge stairs: walking south into the
wall goes down to the stair at the same column, and taking a north-edge stair
goes back up to the cell just north of that wall.
"""

from typing import Optional

from . import defs as d
from .arlq import GameConfig
from .stage_maze import generate_floor_field
from .stage_types import Floor


def south_edge_y(current: Floor) -> int:
    return len(current.field) - 1


def is_south_edge_descent(current: Floor, point: d.Point) -> bool:
    return point in current.down_stairs and point[1] == south_edge_y(current)


def _connection_columns(upper: list[list[str]], lower: list[list[str]]) -> list[int]:
    """Columns open both just above the upper floor's south wall and just
    below the lower floor's north edge."""
    above_wall = len(upper) - 2
    return [
        x for x in range(1, len(upper[0]) - 1)
        if upper[above_wall][x] == d.CHAR_FLOOR and lower[1][x] == d.CHAR_FLOOR
    ]


def build(config: Optional[GameConfig] = None) -> tuple[list[Floor], d.Player]:
    config = config or GameConfig()
    fields = []
    starts = []
    for _ in range(d.STAGE7_FLOORS):
        field, up, _down, _isolated, _filled, components, _split = generate_floor_field(
            None, None, config.corridor_h_width, config.corridor_v_width, 0, 0,
        )
        fields.append((field, components))
        starts.append(up)

    floors = [
        Floor(
            field=field,
            entities=[],
            seen=[[0] * len(field[0]) for _ in field],
            up=start,
            down=start,
            island=None,
            room_components=components,
        )
        for (field, components), start in zip(fields, starts)
    ]
    for upper, lower in zip(floors, floors[1:]):
        columns = _connection_columns(upper.field, lower.field)
        if not columns:
            raise RuntimeError("Stage 7 floors share no open column at their seam")
        wall_y = south_edge_y(upper)
        upper.down_stairs = [(x, wall_y) for x in columns]
        lower.up_stairs = [(x, 0) for x in columns]
        for x in columns:
            lower.field[0][x] = d.CHAR_STAIRS_UP
        upper.down = upper.down_stairs[0]
        lower.up = lower.up_stairs[0]

    start = starts[0]
    player = d.Player(start[0], start[1], 1, d.LP_INIT)
    return floors, player
