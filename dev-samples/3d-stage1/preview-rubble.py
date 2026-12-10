"""Headless sample of the Stage 8 rubble in the sprite GUI: a room on Stage
8's floor split by an east-west wall and, below it, a north-south wall.
The Juggernaut (build-juggernaut.py) has broken two cells of the east-west
wall and gone on north; it has also broken one of the barricades
(build-barricade.py) closing an opening, and two cells of the north-south
wall. Each broken cell shows the rubble (build-rubble.py), cell (x, y)
taking 'ab'[(x + y) % 2]. In the south-west of the room lies what is left
of the bridgehead (build-bridgehead.py --ruins), placed on its two cells
as the game places the bridgehead (by bridgehead-ruins.json).

The game does not draw these yet: their images are laid over the rendered
field afterwards, at the game's scale. The rubble is placed as the rocks
fallen from a pit are (sprite_terrain.TERRAIN_SIDE past each side of its
cell and TERRAIN_OVERHANG north of it), untinted.

    PYTHONPATH=src .venv/bin/python dev-samples/3d-stage1/preview-rubble.py [OUT.jpg] [--scale S]

--scale draws at that UI scale (default 4, the largest; the game starts at
1) and enlarges the result to the size at scale 4 with nearest-neighbour
pixels. RUBBLE_OUT, BARRICADE_OUT, BRIDGEHEAD_OUT and JUGGERNAUT_OUT, as
for the build scripts, show images written elsewhere. Writes heroic/preview-rubble.jpg by
default; needs ImageMagick's `convert`.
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
    Path(__file__).resolve().parent / 'heroic' / 'preview-rubble.jpg')
ASSETS = Path(__file__).resolve().parents[2] / 'src' / 'arlq' / 'assets'
RUBBLE = Path(os.environ.get('RUBBLE_OUT', ASSETS / 'rubble'))
BARRICADES = Path(os.environ.get('BARRICADE_OUT', ASSETS / 'barricade'))
JUGGERNAUT = Path(os.environ.get('JUGGERNAUT_OUT', ASSETS / 'juggernaut'))
BRIDGEHEAD = Path(os.environ.get('BRIDGEHEAD_OUT', ASSETS / 'bridgehead'))
# The pit's canvas reach (sprite_terrain.TERRAIN_SIDE, the fallen rocks'
# TERRAIN_OVERHANG).
SIDE, OVERHANG = 0.25, 0.25
# The room: walls round field rows TOP..BOTTOM and columns LEFT..RIGHT,
# split along row SPLIT (with a four-cell opening from column OPENING) and,
# below it, along column COLUMN.
TOP, BOTTOM, LEFT, RIGHT = 1, 16, 1, 26
SPLIT, OPENING, COLUMN = 6, 15, 21
# Barricades stand in the opening where x + y is even: the Juggernaut
# broke the second (it is rubble), the first still stands.
BARRICADE = (OPENING + 1, SPLIT)
BROKEN = [(8, SPLIT), (9, SPLIT), (OPENING + 3, SPLIT), (COLUMN, 10), (COLUMN, 11)]
JUGGERNAUT_AT, FACING = (8, 2), 'up'
# The bridgehead's ruins: the west of its two cells.
RUINS_AT = (5, 12)

ui = SpriteUI(scale=SCALE)
field = [[d.CHAR_FLOOR] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
for x in range(LEFT, RIGHT + 1):
    field[TOP][x] = field[BOTTOM][x] = field[SPLIT][x] = d.CHAR_WALL
for y in range(TOP, BOTTOM + 1):
    field[y][LEFT] = field[y][RIGHT] = d.CHAR_WALL
for y in range(SPLIT, BOTTOM + 1):
    field[y][COLUMN] = d.CHAR_WALL
for x in range(OPENING, OPENING + 4):
    field[SPLIT][x] = d.CHAR_FLOOR
for x, y in BROKEN:
    field[y][x] = d.CHAR_FLOOR
seen = [[1] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
player = d.Player(12, 10, level=8, lp=d.LP_INIT)
ui.draw_stage(turn=0, player=player, entities=[], field=field, cur_torched=seen,
              torched=seen, known_types=set(), show_entities=False, stage_num=8,
              message='')
ui.window.switch_to()
ui.window.clear()
ui.batch.draw()
cx, cy = ui.cell_size_x, ui.cell_size_y


def overlay(full, image, left, bottom, width, height):
    subprocess.run(['convert', str(full), '(', str(image), '-filter', 'Triangle',
                    '-resize', '%dx%d!' % (round(width), round(height)), ')',
                    '-geometry', '+%d+%d' % (round(left), round(bottom - height)),
                    '-composite', str(full)], check=True)


def centred(full, image, placing, cell, span):
    """Lays `image` over the `span` x `span` cells from `cell`, centred, by
    its `placing` (cells, under, overhang)."""
    x, y = cell
    overlay(full, image, ui._field_col_x(x) + (span - placing['cells']) * cx / 2,
            (y + span + placing['under']) * cy, placing['cells'] * cx,
            (placing['under'] + span + placing['overhang']) * cy)


with tempfile.TemporaryDirectory() as work:
    full = Path(work) / 'full.png'
    pyglet.image.get_buffer_manager().get_color_buffer().save(str(full))
    for x, y in BROKEN:
        overlay(full, RUBBLE / ('rubble-%s.png' % 'ab'[(x + y) % 2]),
                ui._field_col_x(x) - SIDE * cx, (y + 1) * cy,
                (1 + 2 * SIDE) * cx, (1 + OVERHANG) * cy)
    ruins = json.loads((BRIDGEHEAD / 'bridgehead-ruins.json').read_text())
    x, y = RUINS_AT
    overlay(full, BRIDGEHEAD / 'bridgehead-ruins.png',
            ui._field_col_x(x) - ruins['left'] * cx, (y + 1 + ruins['under']) * cy,
            (ruins['left'] + ruins['cells'] + ruins['right']) * cx,
            (ruins['under'] + 1 + ruins['overhang']) * cy)
    x, y = BARRICADE
    centred(full, BARRICADES / ('barricade-ew-%s.png' % 'ab'[(x + y) // 2 % 2]),
            json.loads((BARRICADES / 'barricade.json').read_text()), BARRICADE, 1)
    centred(full, JUGGERNAUT / f'juggernaut-{FACING}.png',
            json.loads((JUGGERNAUT / 'juggernaut.json').read_text()), JUGGERNAUT_AT, 2)
    left = round(ui._field_col_x(LEFT))
    width, height = round((RIGHT - LEFT + 1) * cx), round((BOTTOM - TOP + 1) * cy)
    subprocess.run(['convert', str(full), '-crop', '%dx%d+%d+%d' % (
                        width, height, left, round(TOP * cy)),
                    '+repage', '-filter', 'Point', '-resize', '%d%%' % round(400 / SCALE),
                    '-quality', '90', str(OUT)], check=True)
ui.quit()
print(OUT)
