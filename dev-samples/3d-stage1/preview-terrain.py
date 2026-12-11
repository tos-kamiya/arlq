"""Headless sample of the sprite GUI's terrain, each drawn as in the game and
labelled, in two rows: the two floor tiles, a wall of marble columns, the
up and down stairs, a golem rock, a pit, and the rocks fallen from a pit on
the floor above; the barrier (both checkerboard variants), the reduced
barrier shown near the player while Guardian lowers its damage, the Stage 6
bridgehead (build-bridgehead.py) and the Stage 6 Dungeon Core at each of its
four growth stages (build-dungeon-core.py). The bridgehead and Dungeon Core
images are centred over their two and three cells here, at the game's
scale, placed by their JSON (the bridgehead's may reach past its cells'
sides). A third row has Stage 7's up and down stairs through the outer wall
row two floors share (the seam stairs, here between short walls), a
Dungeon Core shard. A fourth row is Stage 8's: its experimental device
(build-lab-device.py) at each stage of the intro skit, centred over its
three cells, and the cage bars of its lower partition (build-walls.py
--cage) between two columns. A fifth row is Stage 9's: the Mason's
barricades (build-barricade.py), across an east-west passage between two
columns in both looks and across a north-south one in both looks, and the
rubble (build-rubble.py) left where the Juggernaut broke a wall or a
barricade, in both looks.

    PYTHONPATH=src .venv/bin/python dev-samples/3d-stage1/preview-terrain.py [--stage N]

Writes heroic/preview-terrain.jpg (with --stage, preview-terrain-stageN.jpg,
drawn in that stage's terrain look); needs ImageMagick's `convert`.
"""
from pathlib import Path
import argparse
import json
from types import SimpleNamespace
import subprocess
import tempfile
import pyglet

pyglet.options['headless'] = True
# Pyglet's Linux controller module requires X11; no controller in this check.
pyglet.input = SimpleNamespace(get_controllers=lambda: [])

from arlq import defs as d
from arlq.sprites.sprite_funcs import SpriteUI

parser = argparse.ArgumentParser()
parser.add_argument('--stage', type=int)
parser.add_argument('--bridgeheads', action='store_true', help='Compare the bridgeheads and their ruins')
args = parser.parse_args()
STAGE = args.stage
OUT = Path(__file__).resolve().parent / 'heroic' / (
    'preview-terrain.jpg' if STAGE is None else 'preview-terrain-stage%d.jpg' % STAGE)
# Field row of each preview row, and (label, first column, last column) of
# each sample along it.
# The Dungeon Core's growth stages, each on three cells from its column.
CORES = [(growth, 14 + 4 * k) for k, growth in enumerate(d.DUNGEON_CORE_GROWTHS)]
# The experimental device's stages, each on three cells from its column.
DEVICES = [(stage, 2 + 4 * k) for k, stage in enumerate(('idle', 'heat', 'critical'))]
# Stage 8's cage bars between two columns, and Stage 9's barricades by look
# and rubble by look.
CAGE = range(16, 19)
BARRICADES = {(3, 16): 'ew-a', (4, 16): 'ew-b', (9, 16): 'ns-a', (11, 16): 'ns-b'}
RUBBLE = {(15, 16): 'a', (17, 16): 'b'}
ROWS = [
    (4, [('FLOOR A / B', 2, 3), ('WALL (COLUMNS)', 6, 8), ('STAIRS UP', 11, 11),
         ('STAIRS DOWN', 14, 14), ('GOLEM ROCK', 17, 17), ('PIT', 20, 20),
         ('FALLEN ROCKS', 23, 23)]),
    (7, [('BARRIER', 2, 3), ('BARRIER (GUARDIAN)', 6, 7), ('BRIDGEHEAD', 10, 11)]
     + [('CORE ' + growth.upper(), column, column + 2) for growth, column in CORES]),
    (10, [('STAIRS UP (STAGE 7)', 3, 3), ('STAIRS DOWN (STAGE 7)', 9, 9),
          ('CORE SHARD', 14, 14)]),
    (13, [('DEVICE ' + stage.upper(), column, column + 2) for stage, column in DEVICES]
     + [('CAGE BARS (STAGE 8)', CAGE[0], CAGE[-1])]),
    (16, [('BARRICADE E-W A / B', 3, 4), ('BARRICADE N-S A / B', 9, 11),
          ('RUBBLE A / B (STAGE 9)', 15, 17)]),
]
# The game draws seam stairs only in the field's top (up) and bottom (down)
# rows; here they stand in row 10.
SEAM_STAIRS = {(3, 10): 'seam-up', (9, 10): 'seam-down'}
LEFT, RIGHT = 1, CORES[-1][1] + 3
# Barrier cells drawn as when Guardian reduces their damage near the player.
REDUCED_BARRIERS = {(6, 7), (7, 7)}
ASSETS = Path(__file__).resolve().parents[2] / 'src' / 'arlq' / 'assets'
# Images centred over cells: (asset folder, image name, field row, first
# column, cell count).
OVERLAYS = [('bridgehead', 'bridgehead', 7, 10, 2)] + [
    ('dungeon-core', 'dungeon-core-' + growth, 7, column, 3) for growth, column in CORES] + [
    ('lab-device', 'lab-device-' + stage, 13, column, 3) for stage, column in DEVICES]

if args.bridgeheads:
    OUT = OUT.with_name('preview-bridgeheads.jpg')
    LEFT, RIGHT = 9, 24
    ROWS = [(7, [('BRIDGEHEAD', 10, 11), ('RUINS', 14, 15), ('HONJIN', 18, 19), ('HONJIN RUINS', 22, 23)])]
    OVERLAYS = [('bridgehead', 'bridgehead', 7, 10, 2),
                ('bridgehead', 'bridgehead-ruins', 7, 14, 2),
                ('bridgehead', 'bridgehead-honjin', 7, 18, 2),
                ('bridgehead', 'bridgehead-honjin-ruins', 7, 22, 2)]

ui = SpriteUI(scale=4, samurai=args.bridgeheads)
field = [[d.CHAR_FLOOR] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
decor = [[d.DECOR_NONE] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
for x in range(6, 9):
    field[4][x] = d.CHAR_WALL
field[4][11] = d.CHAR_STAIRS_UP
field[4][14] = d.CHAR_STAIRS_DOWN
field[4][17] = d.CHAR_GOLEM_WALL
field[4][20] = d.CHAR_COLLAPSE
decor[4][23] = d.DECOR_FALLEN_ROCKS
for x in (2, 3, 6, 7):
    field[7][x] = d.CHAR_BARRIER
for (x, y), seam in SEAM_STAIRS.items():
    field[y][x] = d.CHAR_STAIRS_UP if seam == 'seam-up' else d.CHAR_STAIRS_DOWN
    for wall in (x - 2, x - 1, x + 1, x + 2):
        field[y][wall] = d.CHAR_WALL
for x in (CAGE[0] - 1, *CAGE, CAGE[-1] + 1):
    field[13][x] = d.CHAR_WALL
for x in CAGE:
    decor[13][x] = d.DECOR_CAGE_BARS
for x in (2, 5):
    field[16][x] = d.CHAR_WALL
for (x, y), look in BARRICADES.items():
    field[y][x] = d.CHAR_BARRICADE
    decor[y][x] = d.DECOR_BARRICADE_PREFIX + look
for (x, y), look in RUBBLE.items():
    decor[y][x] = d.DECOR_RUBBLE_PREFIX + look
draw_terrain = ui._draw_terrain
ui._draw_terrain = lambda pos, char, layer, tint=None: draw_terrain(
    pos, SEAM_STAIRS.get(tuple(pos), char) if char in (d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN)
    else char, layer, tint)
# One shard, in its first variant (core-shard.png).
shard = d.CoreShard(14, 10)
shard.uid = 0
ui._barrier_look = lambda x, y: 'reduced' if (x, y) in REDUCED_BARRIERS else 'light'
seen = [[1] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
# The player stands outside the cropped area.
player = d.Player(2, d.FIELD_HEIGHT - 2, level=8, lp=d.LP_INIT)
ui.draw_stage(turn=0, player=player, entities=[shard], field=field, cur_torched=seen,
              torched=seen, known_types=set(), show_entities=False, stage_num=STAGE or 1,
              message='', decor=decor)
ui.window.switch_to()
ui.window.clear()
ui.batch.draw()
with tempfile.TemporaryDirectory() as work:
    full = Path(work) / 'full.png'
    pyglet.image.get_buffer_manager().get_color_buffer().save(str(full))
    cx, cy = ui.cell_size_x, ui.cell_size_y
    for name, image, row, column, span in OVERLAYS:
        folder = ASSETS / name
        placement = image if name == 'bridgehead' else name
        placing = json.loads((folder / (placement + '.json')).read_text())
        # The bridgehead and device may reach past their cells' sides (`left`,
        # `right`).
        reach_left, reach_right = placing.get('left', 0), placing.get('right', 0)
        image_left = round(ui._field_col_x(column) + (span - placing['cells']) * cx / 2
                           - reach_left * cx)
        image_bottom = round((row + 1 + placing['under']) * cy)
        image_width = round((reach_left + placing['cells'] + reach_right) * cx)
        image_height = round((placing['under'] + 1 + placing['overhang']) * cy)
        subprocess.run(['convert', str(full), '(', str(folder / (image + '.png')),
                        '-resize', '%dx%d!' % (image_width, image_height), ')',
                        '-geometry', '+%d+%d' % (image_left, image_bottom - image_height),
                        '-composite', str(full)], check=True)
    left = round(ui._field_col_x(LEFT))
    width, height = round((RIGHT - LEFT + 1) * cx), round(3 * cy)
    strips = []
    for index, (row, samples) in enumerate(ROWS):
        labels = []
        for label, first, last in samples:
            center = (ui._field_col_x(first) + ui._field_col_x(last) + cx) / 2 - left
            labels += ['-annotate', '+%d+0' % round(center - width / 2), label]
        strip = Path(work) / ('strip%d.png' % index)
        subprocess.run(['convert', str(full), '-crop', '%dx%d+%d+%d' % (
                            width, height, left, round((row - 1) * cy)),
                        '+repage', '(', '-size', '%dx52' % width, 'xc:#1e2230', '-fill',
                        'white', '-pointsize', '20', '-gravity', 'center', *labels, ')',
                        '-append', str(strip)], check=True)
        strips.append(str(strip))
    subprocess.run(['convert', *strips, '-append', '-quality', '90', str(OUT)], check=True)
ui.quit()
print(OUT)
