"""The terminal frontend redraws the last screen after it was too small."""

from types import SimpleNamespace

from arlq.blessed_funcs import BlessedUI


def _ui():
    ui = BlessedUI.__new__(BlessedUI)
    ui.term = SimpleNamespace(width=100, height=30, clear="", home="",
                              bold=lambda text: text)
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


def test_menus_ask_for_the_two_floor_rows_while_that_view_is_on(capsys):
    ui = _ui()
    ui.term.height = 30
    grown = []

    def inkey(timeout=None):
        grown.append(True)
        ui.term.height = 45
        return ""

    ui.term.inkey = inkey
    ui._show_screen("<stage selection>", menu=True)
    assert not grown

    ui.two_floor_view_enabled = True
    ui._show_screen("<stage selection>", menu=True)
    out = capsys.readouterr().out
    assert grown and "80x45" in out
    assert out.endswith("<stage selection>")

    # Other screens, such as a confirmation, still need only 24 lines.
    ui.term.height = 30
    ui._show_screen("<confirm>")
    assert capsys.readouterr().out == "<confirm>"
