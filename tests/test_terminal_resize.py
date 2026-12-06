"""The terminal frontend redraws the last screen after it was too small."""

from types import SimpleNamespace

import pytest

from arlq.blessed_funcs import BlessedUI


def _ui():
    ui = BlessedUI.__new__(BlessedUI)
    ui.term = SimpleNamespace(width=100, height=30, clear="", home="",
                              bold=lambda text: text, length=len,
                              truncate=lambda text, width: text[:width])
    return ui


def _shrink_until_next_key(term):
    """Make the terminal too small; waiting for a key enlarges it again."""
    term.width, term.height = 60, 20

    def inkey(timeout=None):
        term.width, term.height = 100, 30
        return ""

    term.inkey = inkey


def test_a_menu_is_redrawn_after_each_too_small_spell(capsys):
    ui = _ui()
    ui._show_screen("<menu>")
    assert capsys.readouterr().out == "<menu>"

    for _ in range(2):
        _shrink_until_next_key(ui.term)
        ui._wait_for_terminal_size()
        out = capsys.readouterr().out
        assert "80x24" in out
        assert out.endswith("<menu>")


def test_a_large_enough_terminal_does_not_redraw(capsys):
    ui = _ui()
    ui._show_screen("<menu>")
    capsys.readouterr()
    ui._wait_for_terminal_size()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("wide", [False, True])
@pytest.mark.parametrize("floor_pair", [False, True])
@pytest.mark.parametrize("short_width, short_height", [(1, 0), (0, 1), (1, 1)])
def test_resize_frame_shows_which_dimensions_fit(wide, floor_pair, short_width, short_height):
    ui = _ui()
    ui.wide = wide
    ui._screen_needs_floor_pair_rows = floor_pair
    width = 154 if wide else 80
    height = 45 if floor_pair else 24
    ui.term.width, ui.term.height = width - short_width, height - short_height

    rows = ui._terminal_size_warning().splitlines()

    assert len(rows) == ui.term.height
    assert all(len(row) == ui.term.width for row in rows)
    assert rows[0].startswith("┌")
    assert rows[0].endswith("┐") == (not short_width)
    assert rows[-1].startswith("└") == (not short_height)


def test_menus_need_only_24_lines_with_the_two_floor_view_on(capsys):
    ui = _ui()
    ui.two_floor_view_enabled = True
    ui.term.inkey = lambda timeout=None: pytest.fail("waited for a resize")
    ui._show_screen("<stage selection>")
    assert capsys.readouterr().out == "<stage selection>"


@pytest.mark.parametrize("quit_key", ["q", "\x1b"])
def test_the_quit_key_works_while_the_terminal_is_too_small(capsys, quit_key):
    from blessed.keyboard import Keystroke

    ui = _ui()
    ui.term.height = 20
    ui.term.KEY_ESCAPE = 361
    buffered = []
    pressed = iter([Keystroke(""), Keystroke(quit_key, code=361 if quit_key == "\x1b" else None)])

    def inkey(timeout=None):
        if buffered:
            return Keystroke(buffered.pop(0))
        return next(pressed)

    ui.term.inkey = inkey
    ui.term.ungetch = buffered.append
    ui._show_screen("<stage>")
    out = capsys.readouterr().out
    # The screen is not drawn into the small terminal, and q is read next.
    assert "80x24" in out and "<stage>" not in out
    assert str(ui._read_key()) == "q"
