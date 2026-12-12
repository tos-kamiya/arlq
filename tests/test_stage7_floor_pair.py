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


@pytest.mark.parametrize("stage", [7, 9])
def test_view_adds_the_other_floor_only_for_a_floor_pair_ui(stage):
    session = GameSession(stage, seed_str="pair-view")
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


def _terminal(rows):
    """A terminal of `rows` lines; waiting for a key makes it tall enough
    for two floors."""
    class FixedTerminal(Terminal):
        lines = rows

        @property
        def height(self):
            return self.lines

        @property
        def width(self):
            return 100

        def inkey(self, timeout=None, esc_delay=None):
            self.lines = FLOOR_PAIR_TERMINAL_HEIGHT
            return ""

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


def _draw(height, floor, enabled=True):
    ui = BlessedUI(_terminal(height))
    ui.two_floor_view_enabled = enabled
    session = GameSession(7, seed_str="pair-draw")
    session.floor_pair_view = ui.supports_floor_pair_view
    for each in session.floors:
        for y, row in enumerate(each.seen):
            each.seen[y] = [1] * len(row)
    _move_to(session, floor)
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        ui.draw_stage(**session.view())
    return session, ui, output.getvalue()


@pytest.mark.parametrize("floor", [0, 1])
def test_two_floor_view_stacks_floors_with_the_shared_row_of_the_players_floor(floor):
    session, ui, output = _draw(FLOOR_PAIR_TERMINAL_HEIGHT, floor)
    screen = _screen(output, FLOOR_PAIR_TERMINAL_HEIGHT)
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


def test_two_floor_view_asks_for_a_taller_terminal():
    _, ui, output = _draw(FLOOR_PAIR_TERMINAL_HEIGHT - 1, 1)
    assert "80x45" in output
    # The terminal grew while the message was shown; then both floors appear.
    screen = _screen(output.rsplit("80x45", 1)[1], FLOOR_PAIR_TERMINAL_HEIGHT)
    assert ui._field_rows == FLOOR_PAIR_FIELD_HEIGHT
    assert screen[FLOOR_PAIR_FIELD_HEIGHT].startswith("ST: 7")


def test_one_floor_when_the_setting_is_off():
    _, ui, output = _draw(FLOOR_PAIR_TERMINAL_HEIGHT, 1, enabled=False)
    screen = _screen(output, FLOOR_PAIR_TERMINAL_HEIGHT)
    assert ui._field_rows == d.FIELD_HEIGHT
    assert "80x" not in output
    assert screen[d.FIELD_HEIGHT].startswith("ST: 7")
    assert "2/6" in screen[d.FIELD_HEIGHT - 1]


def test_other_screens_need_only_24_lines():
    _, ui, output = _draw(30, 1, enabled=False)
    assert "80x" not in output


def test_shift_keeps_a_pair_that_holds_the_players_floor():
    session = GameSession(7, seed_str="pair-shift")
    session.floor_pair_view = True
    _move_to(session, 1)
    session.floor_pair_top()
    session.shift_floor_pair(1)
    # Floors 2-3 hold the player on floor 2, so they stay after a turn.
    assert session.view()["companion"]["field"] is session.floors[2].field
    session.step((0, 0))
    session.shift_floor_pair(-1)
    session.shift_floor_pair(1)
    assert session.floor_pair_top() == 1
    assert session.view()["floor_view"] is False


def test_shift_shows_a_pair_without_the_player_until_the_next_turn():
    session = GameSession(7, seed_str="pair-browse")
    session.floor_pair_view = True
    session.shift_floor_pair(1)
    session.shift_floor_pair(1)
    view = session.view()
    # Floors 3-4: the upper floor leads, and neither holds the player.
    assert view["field"] is session.floors[2].field
    assert view["floor_view"] is True
    assert view["companion"]["field"] is session.floors[3].field
    assert view["companion_above"] is False
    # Shifting back one more step reaches floors 2-3, still without the player.
    session.shift_floor_pair(-1)
    assert session.view()["field"] is session.floors[1].field
    # Back to the pair of the player's floor after a turn.
    session.end_floor_pair_browse()
    view = session.view()
    assert view["field"] is session.floors[0].field
    assert view["companion"]["field"] is session.floors[1].field


def test_the_floor_pair_stays_within_the_stage():
    session = GameSession(7, seed_str="pair-edge")
    session.floor_pair_view = True
    session.shift_floor_pair(-1)
    assert session.floor_pair_top() == 0
    for _ in range(10):
        session.shift_floor_pair(1)
    assert session._pair_browse_top == len(session.floors) - 2


def test_a_browsed_pair_is_drawn_without_dimming():
    ui = BlessedUI(_terminal(FLOOR_PAIR_TERMINAL_HEIGHT))
    ui.two_floor_view_enabled = True
    session = GameSession(7, seed_str="pair-browse-draw")
    session.floor_pair_view = True
    session.shift_floor_pair(2)
    with contextlib.redirect_stdout(io.StringIO()):
        ui.draw_stage(**session.view())
    assert ui._last_stage[2][2] is False
    session.end_floor_pair_browse()
    with contextlib.redirect_stdout(io.StringIO()):
        ui.draw_stage(**session.view())
    assert ui._last_stage[2][2] is True


def test_shift_moves_the_floor_pair_in_the_game_loop():
    from types import SimpleNamespace

    from arlq import game_engine

    draws = []
    moves = iter([(0, 1), (0, 1), (0, -1), None])
    ui = SimpleNamespace(
        draw_stage=lambda **view: draws.append(view),
        input_direction=moves.__next__,
        shift_direction=True,
        map_mode=False,
        supports_floor_pair_view=True,
    )
    game_engine.run_game(ui, "pair-loop", stage_num=7)

    n = d.STAGE7_FLOORS
    pairs = [(view["floor_label"], view["companion"]["floor_label"]) for view in draws]
    assert pairs == [(f"1/{n}", f"2/{n}"), (f"2/{n}", f"3/{n}"),
                     (f"3/{n}", f"4/{n}"), (f"2/{n}", f"3/{n}")]
    assert all(view["player"].current_floor == 0 for view in draws)


@pytest.mark.parametrize("offset", [0, 5])
def test_stage9_juggernaut_on_the_shared_row_or_lower_floor(offset):
    session = GameSession(9, seed_str="pair-juggernaut")
    session.floor_pair_view = True
    y = d.FIELD_HEIGHT - 1 + offset
    session.juggernaut.position = (12, y)
    ui = BlessedUI(_terminal(FLOOR_PAIR_TERMINAL_HEIGHT))
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        ui.draw_stage(**session.view())
    screen = _screen(output.getvalue(), FLOOR_PAIR_TERMINAL_HEIGHT)
    assert screen[y][12:14] == screen[y + 1][12:14] == "NN"
