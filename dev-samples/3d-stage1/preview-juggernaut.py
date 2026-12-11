"""Headless sample of the Stage 9 Juggernaut in the sprite GUI: its four
facings (build-juggernaut.py) side by side in a walled room on Stage 9's
floor (Stage 7's stepped stone in the ruins' colours of Stages 1-4 and 6;
with --stage N, stage N's look instead), each image
centred over its 2x2 cells by juggernaut.json at the game's scale. The
player and a bison stand beside two of them for scale.

The game does not draw the Juggernaut yet: here its images are laid over
the rendered field afterwards, so they are not ordered with the walls and
characters as they will be in the game.

    PYTHONPATH=src .venv/bin/python dev-samples/3d-stage1/preview-juggernaut.py [OUT.jpg] [--scale S] [--stage N]

--scale draws at that UI scale (default 4, the largest; the game starts at
1) and enlarges the result to the size at scale 4 with nearest-neighbour
pixels, so the detail lost at small scales can be seen. The Juggernaut's
images are shrunk with a linear filter, near the game's mipmaps.

Writes heroic/preview-juggernaut.jpg by default; needs ImageMagick's
`convert`.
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
STAGE = 8
if '--stage' in ARGS:
    at = ARGS.index('--stage')
    STAGE = int(ARGS[at + 1])
    del ARGS[at:at + 2]
OUT = Path(ARGS[0]) if ARGS else (
    Path(__file__).resolve().parent / 'heroic' / 'preview-juggernaut.jpg')
# JUGGERNAUT_OUT, as for build-juggernaut.py, shows images written elsewhere.
ASSETS = Path(os.environ.get('JUGGERNAUT_OUT', Path(__file__).resolve().parents[2]
                             / 'src' / 'arlq' / 'assets' / 'juggernaut'))
# The room: walls round field rows TOP..BOTTOM and columns LEFT..RIGHT.
TOP, BOTTOM, LEFT, RIGHT = 2, 8, 1, 26
# Each facing's body cell (the 2x2's top-left).
FACINGS = [('down', (3, 4)), ('up', (9, 4)), ('left', (15, 4)), ('right', (21, 4))]

ui = SpriteUI(scale=SCALE)
field = [[d.CHAR_FLOOR] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
for x in range(LEFT, RIGHT + 1):
    field[TOP][x] = field[BOTTOM][x] = d.CHAR_WALL
for y in range(TOP, BOTTOM + 1):
    field[y][LEFT] = field[y][RIGHT] = d.CHAR_WALL
seen = [[1] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
player = d.Player(6, 5, level=8, lp=d.LP_INIT)
bison = d.Monster(12, 6, d.CHAR_TO_MONSTER_TRIBE['b'], 1)
ui.draw_stage(turn=0, player=player, entities=[bison], field=field, cur_torched=seen,
              torched=seen, known_types={'b'}, show_entities=False, stage_num=STAGE,
              message='')
ui.window.switch_to()
ui.window.clear()
ui.batch.draw()
placing = json.loads((ASSETS / 'juggernaut.json').read_text())
with tempfile.TemporaryDirectory() as work:
    full = Path(work) / 'full.png'
    pyglet.image.get_buffer_manager().get_color_buffer().save(str(full))
    cx, cy = ui.cell_size_x, ui.cell_size_y
    labels = []
    left = round(ui._field_col_x(LEFT))
    width, height = round((RIGHT - LEFT + 1) * cx), round((BOTTOM - TOP + 2) * cy)
    for facing, (x, y) in FACINGS:
        image_left = round(ui._field_col_x(x) + (2 - placing['cells']) * cx / 2)
        image_bottom = round((y + 2 + placing['under']) * cy)
        image_width = round(placing['cells'] * cx)
        image_height = round((placing['under'] + 2 + placing['overhang']) * cy)
        subprocess.run(['convert', str(full), '(', str(ASSETS / f'juggernaut-{facing}.png'),
                        '-filter', 'Triangle', '-resize', '%dx%d!' % (image_width, image_height), ')',
                        '-geometry', '+%d+%d' % (image_left, image_bottom - image_height),
                        '-composite', str(full)], check=True)
        center = ui._field_col_x(x) + cx - left
        labels += ['-annotate', '+%d+0' % round((center - width / 2) * 4 / SCALE),
                   facing.upper()]
    subprocess.run(['convert', str(full), '-crop', '%dx%d+%d+%d' % (
                        width, height, left, round((TOP - 1) * cy)),
                    '+repage', '-filter', 'Point', '-resize', '%d%%' % round(400 / SCALE),
                    '(', '-size', '%dx52' % round(width * 4 / SCALE), 'xc:#1e2230', '-fill',
                    'white', '-pointsize', '20', '-gravity', 'center', *labels, ')',
                    '-append', '-quality', '90', str(OUT)], check=True)
ui.quit()
print(OUT)
