"""Safe cells and animation frames for the character-mode victory sparkle."""

from . import defs as d

SPARKLE_TICKS_PER_SECOND = 2.5


def _occupied_cells(player, entities, blocked):
    occupied = set(blocked)
    occupied.add((player.x, player.y))
    for entity in entities:
        occupied.add((entity.x, entity.y))
        if isinstance(entity, d.Monster):
            occupied.update(point for point, _ in getattr(entity, "arrow_marks", ()))
            occupied.update(((entity.x - 1, entity.y), (entity.x + 1, entity.y)))
        if isinstance(entity, d.Treasure):
            occupied.update(((entity.x - 1, entity.y), (entity.x + 1, entity.y)))
    occupied.update((member.x, member.y) for member in player.members)
    return occupied


def sparkle_cells(player, entities, field, visible, decor=None, blocked=()):
    occupied = _occupied_cells(player, entities, blocked)
    cells = []
    for y in range(max(0, player.y - 2), min(len(field), player.y + 3)):
        for x in range(max(0, player.x - 2), min(len(field[y]), player.x + 3)):
            if abs(x - player.x) <= 1 and abs(y - player.y) <= 1:
                continue
            if (field[y][x] != d.CHAR_FLOOR or not visible[y][x]
                    or (x, y) in occupied or (decor and decor[y][x])):
                continue
            cells.append((x, y))
    return cells


# Fixed pixel positions and starting ticks for the selected victory animation.
_SPARKLES = (
    (1, 2, 0), (3, 2, 5), (5, 2, 2), (7, 2, 7),
    (0, 5, 6), (0, 8, 1), (0, 11, 4), (0, 14, 8),
    (9, 5, 3), (9, 8, 8), (9, 11, 5), (9, 14, 1),
    (1, 16, 7), (3, 16, 3), (5, 16, 0), (7, 16, 4),
)


def sparkle_frame(cells, tick, center):
    """Show a fixed nine-frame twinkle, clipped to available floor cells."""
    cx, cy = center
    bits = ((1, 8), (2, 16), (4, 32), (64, 128))
    available = set(cells)
    frame = {}
    for pixel_x, pixel_y, start in _SPARKLES:
        point = (cx - 2 + pixel_x // 2, cy - 2 + pixel_y // 4)
        if point in available and (tick - start) % 9 < 3:
            bit = bits[pixel_y % 4][pixel_x % 2]
            frame[point] = frame.get(point, 0) | bit
    return [(point, chr(0x2800 + mask)) for point, mask in frame.items()]


def wide_sparkle_frame(cells, tick, center):
    """Twinkle on a four-dot-wide grid inside each available map cell."""
    cx, cy = center
    bits = ((1, 8), (2, 16), (4, 32), (64, 128))
    available = set(cells)
    frame = {}
    for pixel_x, pixel_y, start in _SPARKLES:
        wide_x = pixel_x * 2 + (start % 2)
        point = (cx - 2 + wide_x // 4, cy - 2 + pixel_y // 4)
        if point in available and (tick - start) % 9 < 3:
            subcell = wide_x % 4 // 2
            key = (point, subcell)
            frame[key] = frame.get(key, 0) | bits[pixel_y % 4][wide_x % 2]
    return [(point, subcell, chr(0x2800 + mask))
            for (point, subcell), mask in frame.items()]


# Iris's ration glow: a small version of the treasure sparkle in the four
# cells beside her, leaving her own glyph in place.
IRIS_SPARKLE_SECONDS = 0.6
IRIS_SPARKLE_FRAMES = 8
# Fixed braille masks each neighbour cycles through, offset per cell (no
# randomness). The cells beside her use any dot; the cell above uses only
# its lower half and the cell below only its upper half, so the twinkle
# stays close to her.
_IRIS_SPARKLE_MASKS = (0x01, 0x10, 0x04 | 0x80, 0x00, 0x08, 0x02 | 0x40, 0x20, 0x00)
_IRIS_SPARKLE_UPPER_MASKS = (0x01, 0x10, 0x02 | 0x08, 0x00, 0x08, 0x01 | 0x10, 0x02, 0x00)
_IRIS_SPARKLE_LOWER_MASKS = (0x04, 0x80, 0x40 | 0x20, 0x00, 0x20, 0x04 | 0x80, 0x40, 0x00)


def iris_sparkle_cells(center, player, entities, field, visible, decor=None, blocked=()):
    """Free, visible floor cells beside Iris for her ration twinkle."""
    occupied = _occupied_cells(player, entities, blocked)
    cx, cy = center
    cells = []
    for x, y in ((cx, cy - 1), (cx + 1, cy), (cx, cy + 1), (cx - 1, cy)):
        if not (0 <= y < len(field) and 0 <= x < len(field[y])):
            continue
        if (field[y][x] != d.CHAR_FLOOR or not visible[y][x]
                or (x, y) in occupied or (decor and decor[y][x])):
            continue
        cells.append((x, y))
    return cells


def iris_sparkle_frame(cells, index, center):
    """The braille characters shown in each cell on frame `index`."""
    frame = []
    for k, point in enumerate(cells):
        masks = (_IRIS_SPARKLE_LOWER_MASKS if point[1] < center[1]
                 else _IRIS_SPARKLE_UPPER_MASKS if point[1] > center[1]
                 else _IRIS_SPARKLE_MASKS)
        mask = masks[(index + 2 * k) % len(masks)]
        if mask:
            frame.append((point, chr(0x2800 + mask)))
    return frame


def wide_iris_sparkle_frame(cells, index, center):
    """Distribute Iris's dots over both halves of each neighbouring cell."""
    bits = ((1, 8), (2, 16), (4, 32), (64, 128))
    frame = []
    for point, char in iris_sparkle_frame(cells, index, center):
        mask = ord(char) - 0x2800
        halves = [0, 0]
        for y, row in enumerate(bits):
            for x, bit in enumerate(row):
                if mask & bit:
                    wide_x = 2 * x + ((index + y) % 2)
                    halves[wide_x // 2] |= row[wide_x % 2]
        frame.extend((point, half, chr(0x2800 + value))
                     for half, value in enumerate(halves) if value)
    return frame


# Stage 7 won with Iris.v2 beside the player: party-popper confetti, braille
# dots that flutter down a region CONFETTI_COLUMNS cells wide centred on the
# player, from CONFETTI_ABOVE rows above it to CONFETTI_BELOW rows below.
# Each bit falls one dot row every `step` ticks, swaying side to side and
# blinking now and then as it turns over, and starts again from the top
# after a pause; the first falls come in one by one. Only free, visible floor
# cells show dots, like the treasure sparkle.
CONFETTI_TICKS_PER_SECOND = 6
CONFETTI_COLUMNS, CONFETTI_ABOVE, CONFETTI_BELOW = 5, 3, 1
# A waiting Iris.v2 this many cells from the player (or one following it)
# is beside it.
CONFETTI_IRIS_REACH = 2
# (terminal color name, RGB)
CONFETTI_COLORS = (
    ("red", (240, 80, 90)), ("yellow", (255, 214, 80)), ("green", (110, 210, 120)),
    ("blue", (90, 160, 250)), ("magenta", (250, 140, 200)), ("white", (245, 245, 235)),
)
_CONFETTI_ROWS = 4 * (CONFETTI_ABOVE + 1 + CONFETTI_BELOW)
_CONFETTI_SWAY = (0, 0, 1, 1, 0, 0, -1, -1)


def _confetti_pieces():
    # Fixed per bit (not the game's random): dot column, fall step in ticks,
    # pause before falling again, sway phase, blink phase and color.
    pieces = []
    for k in range(14):
        step = 1 + (k * 5) % 3 // 2
        cycle = _CONFETTI_ROWS * step + 3 + (k * 7) % 5
        pieces.append({
            'column': (k * 7 + k // 5) % (2 * CONFETTI_COLUMNS),
            'step': step,
            'cycle': cycle,
            'start': (k * 11) % cycle,
            'sway': (k * 3) % len(_CONFETTI_SWAY),
            'blink': k % 4,
            'color': k % len(CONFETTI_COLORS),
        })
    return tuple(pieces)


_CONFETTI = _confetti_pieces()


def iris_v2_beside(player, entities) -> bool:
    """Whether Iris.v2 follows the player or waits close to it."""
    iris = player.iris
    if iris is None or iris.role != d.MEMBER_IRIS_V2:
        return False
    if iris in player.members:
        return True
    return (iris in entities
            and max(abs(iris.x - player.x), abs(iris.y - player.y)) <= CONFETTI_IRIS_REACH)


def confetti_cells(player, entities, field, visible, decor=None, blocked=()):
    """Free, visible floor cells of the confetti region around the player."""
    occupied = _occupied_cells(player, entities, blocked)
    half = CONFETTI_COLUMNS // 2
    cells = []
    for y in range(max(0, player.y - CONFETTI_ABOVE),
                   min(len(field), player.y + CONFETTI_BELOW + 1)):
        for x in range(max(0, player.x - half), min(len(field[y]), player.x + half + 1)):
            if (field[y][x] != d.CHAR_FLOOR or not visible[y][x]
                    or (x, y) in occupied or (decor and decor[y][x])):
                continue
            cells.append((x, y))
    return cells


def confetti_dots(cells, tick, center, dots_per_cell=2):
    """The confetti on frame `tick` as (point, dot column, dot row, color
    index), dot columns counted 0..dots_per_cell-1 within each cell."""
    cx, cy = center
    left = cx - CONFETTI_COLUMNS // 2
    top = cy - CONFETTI_ABOVE
    width = CONFETTI_COLUMNS * dots_per_cell
    widen = dots_per_cell // 2
    available = set(cells)
    dots = []
    for piece in _CONFETTI:
        age = tick - piece['start']
        if age < 0:
            continue
        phase = age % piece['cycle']
        row = phase // piece['step']
        if row >= _CONFETTI_ROWS or (phase + piece['blink']) % 5 == 4:
            continue
        sway = _CONFETTI_SWAY[(row // 2 + piece['sway']) % len(_CONFETTI_SWAY)]
        column = (piece['column'] * widen + sway) % width
        point = (left + column // dots_per_cell, top + row // 4)
        if point in available:
            dots.append((point, column % dots_per_cell, row % 4, piece['color']))
    return dots


def _confetti_chars(dots):
    bits = ((1, 8), (2, 16), (4, 32), (64, 128))
    frame = {}
    for key, column, row, color in dots:
        mask, first = frame.get(key, (0, color))
        frame[key] = (mask | bits[row][column], first)
    return frame


def confetti_frame(cells, tick, center):
    """(point, braille char, color index) per cell; a cell shared by two
    bits takes the first one's color."""
    frame = _confetti_chars(confetti_dots(cells, tick, center))
    return [(point, chr(0x2800 + mask), color) for point, (mask, color) in frame.items()]


def wide_confetti_frame(cells, tick, center):
    """Like confetti_frame on a four-dot-wide grid: (point, subcell, char,
    color index)."""
    dots = [((point, column // 2), column % 2, row, color)
            for point, column, row, color in confetti_dots(cells, tick, center, 4)]
    frame = _confetti_chars(dots)
    return [(point, subcell, chr(0x2800 + mask), color)
            for (point, subcell), (mask, color) in frame.items()]
