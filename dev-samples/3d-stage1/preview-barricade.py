"""Headless sample of the Stage 9 barricades in the sprite GUI: a room on
Stage 9's floor split by an east-west wall with two four-cell openings and,
below it, a north-south wall with one, each closed by barricades on every
other cell (where x + y is even, as the Mason builds them). A barricade in
the east-west wall runs east-west and one in the north-south wall runs
north-south; of the two walls of each orientation (build-barricade.py),
cell (x, y) takes 'ab'[(x + y) // 2 % 2], so they take turns along a row or
a column. The Juggernaut (build-juggernaut.py) waits facing north below the
first opening, and the player stands beyond it.

The game does not draw the barricades or the Juggernaut yet: their images
are laid over the rendered field afterwards, at the game's scale, by their
JSON, the barricades first, then the Juggernaut south of them.

    PYTHONPATH=src .venv/bin/python dev-samples/3d-stage1/preview-barricade.py [OUT.jpg] [--scale S]

--scale draws at that UI scale (default 4, the largest; the game starts at
1) and enlarges the result to the size at scale 4 with nearest-neighbour
pixels. BARRICADE_OUT and JUGGERNAUT_OUT, as for the build scripts, show
images written elsewhere. Writes heroic/preview-barricade.jpg by default;
needs ImageMagick's `convert`.
"""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pyglet

pyglet.options['headless'] = True
# Pyglet's Linux controller module requires X11; no controller in this check.
pyglet.input = SimpleNamespace(get_controllers=lambda: [])

from arlq import defs as d
from arlq.sprites.sprite_funcs import SpriteUI

ARGS = sys.argv[1:]
SCALE = 4.0
if '--scale' in ARGS:
    at = ARGS.index('--scale')
    SCALE = float(ARGS[at + 1])
    del ARGS[at:at + 2]
OUT = Path(ARGS[0]) if ARGS else (
    Path(__file__).resolve().parent / 'heroic' / 'preview-barricade.jpg')
ASSETS = Path(__file__).resolve().parents[2] / 'src' / 'arlq' / 'assets'
BARRICADES = Path(os.environ.get('BARRICADE_OUT', ASSETS / 'barricade'))
JUGGERNAUT = Path(os.environ.get('JUGGERNAUT_OUT', ASSETS / 'juggernaut'))
# The room: walls round field rows TOP..BOTTOM and columns LEFT..RIGHT,
# split by a wall along row SPLIT with four-cell openings from each column
# in OPENINGS, and below it by a wall along column COLUMN with a four-cell
# opening from row COLUMN_OPENING.
TOP, BOTTOM, LEFT, RIGHT = 1, 16, 1, 26
SPLIT, OPENINGS = 6, (7, 17)
COLUMN, COLUMN_OPENING = 23, 9
# (cell, orientation) of each barricade.
BARRICADE_CELLS = [((x, SPLIT), 'ew') for first in OPENINGS for x in range(first, first + 4)
              if (x + SPLIT) % 2 == 0] + [
    ((COLUMN, y), 'ns') for y in range(COLUMN_OPENING, COLUMN_OPENING + 4)
    if (COLUMN + y) % 2 == 0]
# The Juggernaut's body cell (its 2x2's top-left) and facing.
JUGGERNAUT_AT, FACING = (8, 8), 'up'

ui = SpriteUI(scale=SCALE)
field = [[d.CHAR_FLOOR] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
for x in range(LEFT, RIGHT + 1):
    field[TOP][x] = field[BOTTOM][x] = field[SPLIT][x] = d.CHAR_WALL
for y in range(TOP, BOTTOM + 1):
    field[y][LEFT] = field[y][RIGHT] = d.CHAR_WALL
for first in OPENINGS:
    for x in range(first, first + 4):
        field[SPLIT][x] = d.CHAR_FLOOR
for y in range(SPLIT, BOTTOM + 1):
    if not COLUMN_OPENING <= y < COLUMN_OPENING + 4:
        field[y][COLUMN] = d.CHAR_WALL
seen = [[1] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
player = d.Player(9, 3, level=8, lp=d.LP_INIT)
ui.draw_stage(turn=0, player=player, entities=[], field=field, cur_torched=seen,
              torched=seen, known_types=set(), show_entities=False, stage_num=8,
              message='')
ui.window.switch_to()
ui.window.clear()
ui.batch.draw()
cx, cy = ui.cell_size_x, ui.cell_size_y


def overlay(full, image, placing, cell, span):
    """Lays `image` over the `span` x `span` cells from `cell`, centred, by
    its `placing` (cells, under, overhang)."""
    x, y = cell
    left = round(ui._field_col_x(x) + (span - placing['cells']) * cx / 2)
    bottom = round((y + span + placing['under']) * cy)
    width = round(placing['cells'] * cx)
    height = round((placing['under'] + span + placing['overhang']) * cy)
    subprocess.run(['convert', str(full), '(', str(image), '-filter', 'Triangle',
                    '-resize', '%dx%d!' % (width, height), ')',
                    '-geometry', '+%d+%d' % (left, bottom - height),
                    '-composite', str(full)], check=True)


with tempfile.TemporaryDirectory() as work:
    full = Path(work) / 'full.png'
    pyglet.image.get_buffer_manager().get_color_buffer().save(str(full))
    barricade = json.loads((BARRICADES / 'barricade.json').read_text())
    for (x, y), orientation in BARRICADE_CELLS:
        variant = 'ab'[(x + y) // 2 % 2]
        overlay(full, BARRICADES / f'barricade-{orientation}-{variant}.png', barricade,
                (x, y), 1)
    juggernaut = json.loads((JUGGERNAUT / 'juggernaut.json').read_text())
    overlay(full, JUGGERNAUT / f'juggernaut-{FACING}.png', juggernaut, JUGGERNAUT_AT, 2)
    left = round(ui._field_col_x(LEFT))
    width, height = round((RIGHT - LEFT + 1) * cx), round((BOTTOM - TOP + 1) * cy)
    subprocess.run(['convert', str(full), '-crop', '%dx%d+%d+%d' % (
                        width, height, left, round(TOP * cy)),
                    '+repage', '-filter', 'Point', '-resize', '%d%%' % round(400 / SCALE),
                    '-quality', '90', str(OUT)], check=True)
ui.quit()
print(OUT)
