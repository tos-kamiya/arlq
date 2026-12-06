"""arlq (Pyglet) Stage 7 two-floor view: docs/stage7-two-floor-view-spec.md."""

from types import SimpleNamespace

import pytest

from arlq import defs as d
from arlq.game_session import GameSession
from arlq.pyglet_funcs import FLOOR_PAIR_FIELD_ROWS, PygletUI

SHARED = d.FIELD_HEIGHT - 1


def _ui(screen_height=2000):
    ui = PygletUI.__new__(PygletUI)
    ui._initialize_state()
    ui.field_width, ui.field_height = d.FIELD_WIDTH, d.FIELD_HEIGHT
    ui._set_scaled_dimensions()
    sizes = []
    ui.window = SimpleNamespace(
        fullscreen=False, screen=SimpleNamespace(height=screen_height),
        set_size=lambda width, height: sizes.append((width, height)),
        dispatch_events=lambda: None,
    )
    ui.two_floor_view_enabled = True
    ui.map_mode = False
    calls = []
    ui._clear_drawables = lambda: None
    ui._flip = lambda: None
    ui._draw_floor = lambda **kw: calls.append(
        ("floor", kw["field"], ui._origin_rows, ui._dimmed_drawing,
         kw.get("skip_row"), kw.get("label_row")))
    ui.draw_status_bar = lambda *args: calls.append(("status", ui._origin_rows))
    return ui, calls, sizes


def _view(ui, floor):
    session = GameSession(7, seed_str="gui-pair")
    session.floor_pair_view = ui.supports_floor_pair_view
    session.floor[0] = floor
    session.player.current_floor = floor
    return session, session.view()


@pytest.mark.parametrize("floor", [0, 1])
def test_the_other_floor_is_drawn_dimmed_first_then_the_players_floor(floor):
    ui, calls, sizes = _ui()
    session, view = _view(ui, floor)
    ui.draw_stage(**view)

    upper, lower = session.floors[0].field, session.floors[1].field
    other, own = (upper, lower) if floor else (lower, upper)
    assert calls == [
        ("floor", other, 0 if floor else SHARED, True,
         SHARED if floor else 0, 0 if floor else None),
        ("floor", own, SHARED if floor else 0, False,
         None, None if floor else 0),
        ("status", SHARED),
    ]
    assert sizes == [(ui.window_width, (FLOOR_PAIR_FIELD_ROWS + 2) * ui.cell_size_y)]
    # Effects and the mouse use the player's floor afterwards.
    assert ui._origin_rows == (SHARED if floor else 0)


def test_mouse_cells_are_on_the_players_floor():
    ui, _, _ = _ui()
    _, view = _view(ui, 1)
    ui.draw_stage(**view)
    top = ui.window_height
    # The lower half is the player's floor 2; its row 0 is the shared row.
    assert ui._path_cell_at(5, top - (SHARED + 0.5) * ui.cell_size_y) == (0, 0)
    assert ui._path_cell_at(5, top - 0.5 * ui.cell_size_y) is None


def test_one_floor_when_two_do_not_fit_on_the_screen():
    ui, calls, sizes = _ui(screen_height=600)
    _, view = _view(ui, 1)
    ui.draw_stage(**view)
    assert [call[0] for call in calls] == ["floor", "status"]
    assert calls[-1] == ("status", 0)
    assert sizes == []


def test_sprite_ui_does_not_use_the_two_floor_view():
    from arlq.sprites.sprite_funcs import SpriteUI

    ui = SpriteUI.__new__(SpriteUI)
    ui.two_floor_view_enabled = True
    assert ui.supports_floor_pair_view is False
