"""Stage 7 two-floor view: docs/stage7-two-floor-view-spec.md."""

import contextlib
import io
import re

import pytest
from blessed import Terminal

from arlq import defs as d
from arlq.blessed_funcs import FLOOR_PAIR_FIELD_HEIGHT, FLOOR_PAIR_TERMINAL_HEIGHT, BlessedUI
from arlq.game_session import GameSession


def _move_to(session, floor):
    session.floor[0] = floor
    session.player.current_floor = floor


def test_floor_pair_changes_only_when_the_player_leaves_it():
    session = GameSession(7, seed_str="pair-rule")
    tops = []
    for floor in (0, 1, 2, 3, 2, 1, 0, 5, 0):
        _move_to(session, floor)
        tops.append(session.floor_pair_top())
    # Pairs: 1-2, 1-2, 2-3, 3-4, 3-4, 2-3, 1-2, 5-6, 1-2 (1-based floors).
    assert tops == [0, 0, 1, 2, 2, 1, 0, 4, 0]


def test_view_adds_the_other_floor_only_for_a_floor_pair_ui():
    session = GameSession(7, seed_str="pair-view")
    assert "companion" not in session.view()

    session.floor_pair_view = True
    view = session.view()
    assert view["companion"]["field"] is session.floors[1].field
    assert view["companion"]["floor_view"] is True
    assert view["companion_above"] is False

    _move_to(session, 1)
    view = session.view()
    assert view["companion"]["field"] is session.floors[0].field
    assert view["companion_above"] is True
    # Browsing another floor shows that floor alone.
    assert "companion" not in session.view(3)


def test_other_stages_never_get_a_floor_pair():
    session = GameSession(6, seed_str="pair-stage6")
    session.floor_pair_view = True
    assert "companion" not in session.view()


def _terminal(height):
    class FixedTerminal(Terminal):
        @property
        def height(self):
            return height

        @property
        def width(self):
            return 100

    return FixedTerminal(kind="xterm-256color", force_styling=True)


def _screen(output, height, width=100):
    grid = [[" "] * width for _ in range(height)]
    row = col = 0
    for token in re.split(r"(\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][0-9A-B])", output):
        if not token:
            continue
        if token.startswith("\x1b"):
            move = re.fullmatch(r"\x1b\[(\d+);(\d+)H", token)
            if move:
                row, col = int(move[1]) - 1, int(move[2]) - 1
            continue
        for char in token:
            if 0 <= row < height and 0 <= col < width:
                grid[row][col] = char
            col += 1
    return ["".join(line) for line in grid]


def _draw(height, floor):
    session = GameSession(7, seed_str="pair-draw")
    session.floor_pair_view = True
    for each in session.floors:
        for y, row in enumerate(each.seen):
            each.seen[y] = [1] * len(row)
    _move_to(session, floor)
    ui = BlessedUI(_terminal(height))
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        ui.draw_stage(**session.view())
    return session, ui, _screen(output.getvalue(), height)


@pytest.mark.parametrize("floor", [0, 1])
def test_tall_terminal_stacks_two_floors_with_the_shared_row_of_the_players_floor(floor):
    session, ui, screen = _draw(FLOOR_PAIR_TERMINAL_HEIGHT, floor)
    upper = session.floors[0]
    shared = d.FIELD_HEIGHT - 1
    assert ui._field_rows == FLOOR_PAIR_FIELD_HEIGHT
    assert ui._map_y_offset == (shared if floor else 0)
    assert screen[FLOOR_PAIR_FIELD_HEIGHT].startswith("ST: 7")
    x = upper.down_stairs[0][0]
    assert screen[shared][x] == (d.CHAR_STAIRS_UP if floor else d.CHAR_STAIRS_DOWN)
    assert "1/6" in screen[0]
    assert "2/6" in screen[FLOOR_PAIR_FIELD_HEIGHT - 1]
    # The player is drawn on their own floor's rows.
    py = session.player.y + (shared if floor else 0)
    assert screen[py][session.player.x] == "@"


def test_short_terminal_falls_back_to_one_floor():
    session, ui, screen = _draw(FLOOR_PAIR_TERMINAL_HEIGHT - 1, 1)
    assert ui._field_rows == d.FIELD_HEIGHT
    assert ui._map_y_offset == 0
    assert screen[d.FIELD_HEIGHT].startswith("ST: 7")
    assert "2/6" in screen[d.FIELD_HEIGHT - 1]
