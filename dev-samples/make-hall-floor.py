"""Stage 7 floor tiles: flat light stone, some tiles set a step lower.

Usage (from the repository root):
    .venv/bin/python dev-samples/make-hall-floor.py src/arlq/assets/floor
    .venv/bin/python dev-samples/make-hall-floor.py src/arlq/assets/floor \
        --step-depth 10 --prefix ruins-hall-

--step-depth sets how far tile b is sunk (STEP_DEPTH by default) and
--prefix the file names (hall- by default). Stage 9's floor uses the second
line: the same tiles with a step a quarter as deep.

The folder must hold the ruins' floor-a.png and floor-b.png, whose grain the
tiles take.

Each tile is modelled as a real floor slab, laid in the field, seen at the
game's view angle (the sprites' 60-degree view) and lit by a light from high
above, a little to the upper left. Tile a is flat and level. Tile b is just as
flat but sunk a step below its four neighbours: the game lays it only in the
top-left cell of each 2x2 block (FLOOR_PATTERNS in sprites/sprite_terrain.py),
so its neighbours are all tile a. Its edges show what the step does to the
light:

- along the top, the step's north wall, which faces the camera and turns away
  from the light, so it is dark;
- below that, the shadow the raised north rim casts on the sunken floor;
- along the left, the shadow the raised west rim casts.

The east and west walls are seen edge-on and the south wall faces away from
the camera, so none of them shows. Both floors have the same color and
brightness: only these edges mark the sunken tiles. Shadows lean a little blue,
like shade under an open sky. The surface carries the stone grain of the
ruins' flagstones (floor-a.png and floor-b.png in the same folder), without
their dark edges. The tiles stay near neutral; the game's floor tint sets
their color.
"""
import math
import struct
import sys
import zlib
from pathlib import Path

import pyglet

# Same size as the other floor tiles (floor-a.png and so on).
WIDTH, HEIGHT = 150, 200
# Brightness of the lit floor (0-255), which the floor tint was chosen for.
FLOOR_VALUE = 209.0
# World axes: x east (right), y up out of the floor, z north (up the screen).
# The camera looks down at VIEW_ELEVATION, so a length along z shows
# sin(VIEW_ELEVATION) as long on screen, and a height h moves a point
# h * cos(VIEW_ELEVATION) up the screen. Units are tile pixels across; a field
# cell shows the tile at roughly a tenth of its size.
VIEW_ELEVATION = math.radians(60)
# How far tile b is sunk below its neighbours (--step-depth changes it).
STEP_DEPTH = 40
ARGS = sys.argv[1:]
PREFIX = 'hall-'
if '--step-depth' in ARGS:
    at = ARGS.index('--step-depth')
    STEP_DEPTH = float(ARGS[at + 1])
    del ARGS[at:at + 2]
if '--prefix' in ARGS:
    at = ARGS.index('--prefix')
    PREFIX = ARGS[at + 1]
    del ARGS[at:at + 2]
# Light: from high above (LIGHT_ELEVATION over the floor), a little to the
# upper left (LIGHT_AZIMUTH from north toward west).
LIGHT_ELEVATION = math.radians(65)
LIGHT_AZIMUTH = math.radians(45)
# Brightness, relative to the lit floor, of the floor in a cast shadow and of
# the step's wall, both lit only by the sky.
SHADOW_LIGHT = 0.75
WALL_LIGHT = 0.68
# Color of the sky light in the shadows (multiplied in; blue kept whole).
SHADOW_COLOR = (0.88, 0.94, 1.0)
# Samples per pixel along each axis, to soften the shadow edges.
SUPERSAMPLE = 4
# Stone grain: the flagstones' brightness over its blur (radius GRAIN_BLUR),
# taken from inside GRAIN_MARGIN pixels of their edges (to leave out their
# dark bevel) and stretched over the whole tile; GRAIN_STRENGTH scales it.
GRAIN_BLUR = 6
GRAIN_MARGIN = 12
GRAIN_STRENGTH = 1.0

_LIGHT_UP = math.sin(LIGHT_ELEVATION)
_LIGHT_FLAT = math.cos(LIGHT_ELEVATION)
# How far the rims' shadows reach across the sunken floor (floor units).
SHADOW_FROM_NORTH = STEP_DEPTH * _LIGHT_FLAT * math.cos(LIGHT_AZIMUTH) / _LIGHT_UP
SHADOW_FROM_WEST = STEP_DEPTH * _LIGHT_FLAT * math.sin(LIGHT_AZIMUTH) / _LIGHT_UP
# Screen height of the north wall.
WALL_HEIGHT = STEP_DEPTH * math.cos(VIEW_ELEVATION)


def save_png(path, w, h, rgba):
    raw = b''.join(b'\0' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(kind, body):
        return (struct.pack('>I', len(body)) + kind + body
                + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff))
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def box_blur(values, w, h, r):
    for horizontal in (True, False):
        out = [0.0] * (w * h)
        for line in range(h if horizontal else w):
            idx = ([line * w + x for x in range(w)] if horizontal
                   else [y * w + line for y in range(h)])
            n = len(idx)
            for i in range(n):
                lo, hi = max(0, i - r), min(n - 1, i + r)
                out[idx[i]] = sum(values[idx[j]] for j in range(lo, hi + 1)) / (hi - lo + 1)
        values = out
    return values


def stone_grain(path):
    """Per-pixel brightness factor (mean 1) of the flagstone at `path`, with
    its bevel and edges removed."""
    image = pyglet.image.load(str(path))
    w, h = image.width, image.height
    data = image.get_image_data().get_data('RGBA', w * 4)
    rows = [data[(h - 1 - y) * w * 4:(h - y) * w * 4] for y in range(h)]  # top first
    lum = [sum(row[x * 4:x * 4 + 3]) / 3 for row in rows for x in range(w)]
    blur = box_blur(lum, w, h, GRAIN_BLUR)
    ratio = [v / max(b, 1) for v, b in zip(lum, blur)]
    inner_w, inner_h = w - 2 * GRAIN_MARGIN - 1, h - 2 * GRAIN_MARGIN - 1

    def at(x, y):
        # Bilinear sample of the inner area, stretched over the tile.
        fx = GRAIN_MARGIN + (x + 0.5) / WIDTH * inner_w
        fy = GRAIN_MARGIN + (y + 0.5) / HEIGHT * inner_h
        ix, iy = int(fx), int(fy)
        tx, ty = fx - ix, fy - iy
        top = ratio[iy * w + ix] * (1 - tx) + ratio[iy * w + ix + 1] * tx
        bottom = ratio[(iy + 1) * w + ix] * (1 - tx) + ratio[(iy + 1) * w + ix + 1] * tx
        return top * (1 - ty) + bottom * ty
    grain = [[at(x, y) for x in range(WIDTH)] for y in range(HEIGHT)]
    mean = sum(map(sum, grain)) / (WIDTH * HEIGHT)
    return [[1 + GRAIN_STRENGTH * (g / mean - 1) for g in row] for row in grain]


def sunken_light(x, y):
    """(light, in shade) at screen point (x, y) of tile b, with light 1 for the
    lit floor. The tile's top edge is the raised rim's edge; the sunken floor
    seen below the wall starts WALL_HEIGHT further down."""
    if y < WALL_HEIGHT:
        return WALL_LIGHT, True
    # Distance into the sunken floor from its north edge, in floor units.
    z_from_north = (y - WALL_HEIGHT) / math.sin(VIEW_ELEVATION)
    if z_from_north < SHADOW_FROM_NORTH or x < SHADOW_FROM_WEST:
        return SHADOW_LIGHT, True
    return 1.0, False


def tile(sunken, grain):
    out = bytearray()
    n = SUPERSAMPLE
    for y in range(HEIGHT):
        for x in range(WIDTH):
            total = [0.0, 0.0, 0.0]
            for j in range(n):
                for i in range(n):
                    if sunken:
                        light, shade = sunken_light(x + (i + 0.5) / n, y + (j + 0.5) / n)
                    else:
                        light, shade = 1.0, False
                    color = SHADOW_COLOR if shade else (1.0, 1.0, 1.0)
                    for c in range(3):
                        total[c] += FLOOR_VALUE * light * color[c]
            g = grain[y][x]
            out += bytes((*(min(255, round(g * t / (n * n))) for t in total), 255))
    return bytes(out)


if __name__ == '__main__':
    out_dir = Path(ARGS[0])
    print(f'wall {WALL_HEIGHT:.1f} px, north shadow {SHADOW_FROM_NORTH * math.sin(VIEW_ELEVATION):.1f} px,'
          f' west shadow {SHADOW_FROM_WEST:.1f} px')
    for name, sunken, stone in ((PREFIX + 'a.png', False, 'floor-a.png'),
                                (PREFIX + 'b.png', True, 'floor-b.png')):
        save_png(out_dir / name, WIDTH, HEIGHT, tile(sunken, stone_grain(out_dir / stone)))
        print(name)
