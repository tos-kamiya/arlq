"""Stage 8: a placeholder for the tutorial of Stage 9's Mason and
Juggernaut, to be laid out later."""

from . import defs as d
from .stage_types import Floor

# One screen; `@` is where the player starts.
STAGE8_TUTORIAL_MAP = """
###########################################################################
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#   @                                                                     #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
#                                                                         #
###########################################################################
"""


def build() -> tuple[list[Floor], d.Player]:
    rows = STAGE8_TUTORIAL_MAP.strip("\n").splitlines()
    if len(rows) != d.FIELD_HEIGHT or any(len(row) > d.FIELD_WIDTH for row in rows):
        raise ValueError("Stage 8 ASCII map dimensions do not match the field")
    field = [[d.CHAR_WALL] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
    start = None
    for y, row in enumerate(rows):
        for x, glyph in enumerate(row):
            if glyph == d.CHAR_WALL:
                continue
            if glyph not in (d.CHAR_FLOOR, "@"):
                raise ValueError(f"Unsupported Stage 8 glyph: {glyph!r}")
            field[y][x] = d.CHAR_FLOOR
            if glyph == "@":
                start = (x, y)
    if start is None:
        raise ValueError("Stage 8 map needs an @ marker")
    floor = Floor(
        field, [], [[0] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)],
        start, (0, 0), None,
    )
    return [floor], d.Player(*start, 1, d.LP_INIT)
