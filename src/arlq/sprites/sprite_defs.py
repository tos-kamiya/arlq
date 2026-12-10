"""Display constants shared by the sprite frontend's modules."""

import math

from .. import defs as d

# A character in one of the four cells next to the player, the one the next
# step would meet, is drawn this much larger (its ground disc keeps its size).
NEIGHBOR_SCALE = 1.3
# Every sprite uses one scale: this many source pixels (an amoeba's width
# before the amoebas were shrunk to 0.9) span 1.8 cell widths. Larger models
# therefore give larger sprites.
SPRITE_REFERENCE_PIXELS = 186
# The export camera looks 60 degrees down at a point 0.35 units above each
# model's ground origin, at 256 px per 2.6 units, with crops symmetric about
# that point; the feet are therefore this many source pixels below the image
# centre. Sprites are placed so their feet rest on the cell centre.
SPRITE_GROUND_OFFSET_PIXELS = 0.35 * math.cos(math.radians(60)) * 256 / 2.6
# Gold tint of ordinary stair flights and the floor transition's landing.
TERRAIN_TINT = (255, 222, 150)
# Stair and pit images reach TERRAIN_SIDE cells past each side of their cell
# and TERRAIN_OVERHANG cells into the cell to the north. A side is drawn only
# where the neighbouring cell is explored plain floor; elsewhere it is
# cropped away.
TERRAIN_SIDE = 0.25
TERRAIN_OVERHANG = {d.CHAR_STAIRS_UP: 0.5, d.CHAR_STAIRS_DOWN: 0.5,
                    'seam-up': 0.5, 'seam-down': 0.5,
                    d.CHAR_COLLAPSE: 0.25,
                    d.DECOR_FALLEN_ROCKS: 0.25,
                    'rubble-a': 0.25, 'rubble-b': 0.25}
# Image key of the golem's rubble.
ROCK_SPRITE = 'golem rock'
# Field cells are wider than the text GUI's (13) so characters overflow
# their cells less; sprites and their discs keep the CELL_SIZE_X-based size.
SPRITE_CELL_SIZE_X = 15
# Keep an integer 30x40 pixel grid per field cell at every window size.
LOW_RESOLUTION_DETAIL_SCALE = 2.0
# The most of the screen's height the window grows to for Stage 7's two
# floors (the rest is left to the title bar and panels).
FLOOR_PAIR_SCREEN_SHARE = 0.95
# Opacity of the black over the floor the player is not on.
FLOOR_PAIR_DIM_ALPHA = 110
# Radius in cell widths of the ground disc under each sprite (see
# sprite_images.ground_disc_image).
GROUND_DISC_RADIUS = 1.3
# Sprite width units drawn per cell of the Dungeon Core image (its "cells" in
# dungeon-core.json). Its pillars span 1.7 of those cells, so they then match
# the treasure chest's visible width.
DUNGEON_CORE_CELL_UNITS = 1.2
