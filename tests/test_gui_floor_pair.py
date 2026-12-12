"""arlq (Pyglet) Stage 7 two-floor view: docs/stage7-two-floor-view-spec.md."""

from types import SimpleNamespace

import pytest

from arlq import defs as d
from arlq import pyglet_funcs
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
    ui._draw_floor_view = lambda **kw: calls.append(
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
    ui.font_size = 11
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
    assert ui.font_size == 11
    # Effects and the mouse use the player's floor afterwards.
    assert ui._origin_rows == (SHARED if floor else 0)


def test_font_fitting_searches_smaller_sizes_and_accounts_for_line_height(monkeypatch):
    ui, _, _ = _ui()
    ui.font_name = "monospace"
    monkeypatch.setattr(pyglet_funcs, "_font_glyph_metrics",
                        lambda name, size, weight: (size, size, size * 2))

    assert ui._font_size_for_cells(16, 25) == 12


def test_text_grid_width_comes_from_courier_prime_at_the_scaled_row_height(monkeypatch):
    def metrics(name, size, weight):
        assert name == "Courier Prime"
        return size + (7 if weight == "bold" else 6), size, size * 2

    monkeypatch.setattr(pyglet_funcs, "_font_glyph_metrics", metrics)
    ui, _, _ = _ui()
    ui.scale = 1.25
    ui._set_scaled_dimensions()

    assert ui._map_font == ("Courier Prime", 12)
    assert (ui.cell_size_x, ui.cell_size_y) == (19, 25)
    assert ui.field_pixel_width == (ui.field_width + 1) * ui.cell_size_x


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


def _sprite_ui(height):
    from arlq.sprites.sprite_funcs import SpriteUI

    ui = SpriteUI.__new__(SpriteUI)
    ui._initialize_state()
    ui.field_width, ui.field_height = d.FIELD_WIDTH, d.FIELD_HEIGHT
    ui._menu_cell_size_y = 20
    ui._hud_row_height = 20
    ui.scale = 1.0
    ui.cell_size_x, ui.cell_size_y = 15, 20
    ui._horizontal_scroll_px = 0
    ui._camera_follow_player = True
    ui._last_camera_player_pos = None
    ui._menu_active = False
    ui._map_pixel_width = 0
    ui.strength_column_padding = 4
    ui._select_font_size = lambda: None
    ui._update_strength_column_width = lambda: None
    ui._draw_rebuilding_message = lambda: None
    ui.window_width, ui.window_height = 1200, height
    ui.two_floor_view_enabled = True
    return ui


def test_sprite_ui_shows_two_floors_from_twice_the_smallest_window_height():
    ui = _sprite_ui(0)
    _sprite_window(ui, fullscreen=True)
    smallest = ui._minimum_window_height()
    ui.window_height = 2 * smallest
    assert ui.supports_floor_pair_view and ui._floor_pair_fits()
    ui.window_height = 2 * smallest - 1
    assert not ui._floor_pair_fits()
    # The setting decides whether the session pairs floors; the window
    # decides each frame.
    assert ui.supports_floor_pair_view
    ui.two_floor_view_enabled = False
    assert not ui.supports_floor_pair_view


def _sprite_window(ui, screen_height=2000, fullscreen=False):
    ui.resize_events = []

    def set_size(width, height):
        ui.resize_events.append((width, height))
        ui.window.size = (width, height)

    ui.window = SimpleNamespace(
        fullscreen=fullscreen, screen=SimpleNamespace(height=screen_height),
        size=(ui.window_width, ui.window_height), set_size=set_size,
        dispatch_events=lambda: None,
    )
    ui.window.get_size = lambda: ui.window.size


def test_sprite_window_grows_to_two_floors_at_the_same_scale_and_back():
    ui = _sprite_ui(480)
    _sprite_window(ui)
    ui._on_window_resize(1200, 480, relayout=True)
    scale = ui.scale
    assert ui._floor_pair_fits()
    ui._set_floor_pair_window(True)
    assert ui.scale == pytest.approx(scale, abs=0.01)
    assert ui.window_height == round(FLOOR_PAIR_FIELD_ROWS * ui.cell_size_y
                                     + 2 * ui._hud_row_height)
    # Once per stage: back to one floor and two again keeps the window.
    ui._set_floor_pair_window(False)
    ui._set_floor_pair_window(True)
    assert len(ui.resize_events) == 1
    ui._leave_floor_pair_view()
    assert ui.window.get_size() == (1200, 480)
    assert ui.window_height == 480 and not ui._floor_pair_window


def test_sprite_window_grows_only_within_the_screen():
    ui = _sprite_ui(480)
    _sprite_window(ui, screen_height=700)
    ui._on_window_resize(1200, 480, relayout=True)
    scale = ui.scale
    ui._set_floor_pair_window(True)
    assert ui.window_height == 665
    assert ui.scale < scale
    assert FLOOR_PAIR_FIELD_ROWS * ui.cell_size_y + 2 * ui._hud_row_height == pytest.approx(665)


def test_sprite_full_screen_fits_two_floors_by_scale():
    ui = _sprite_ui(1000)
    _sprite_window(ui, fullscreen=True)
    ui._set_floor_pair_window(True)
    assert ui.resize_events == []
    assert FLOOR_PAIR_FIELD_ROWS * ui.cell_size_y + 2 * ui._hud_row_height == pytest.approx(1000)


def test_sprite_one_floor_when_even_the_grown_window_is_too_low():
    ui = _sprite_ui(400)
    _sprite_window(ui, screen_height=500)
    assert not ui._floor_pair_fits()


def test_sprite_rows_of_the_lower_floor_are_painted_after_the_upper_floor():
    ui = _sprite_ui(1000)
    ui._row_groups = {}
    upper_last = ui._row_group(d.FIELD_HEIGHT - 2, 'mark').order
    ui._origin_rows = d.FIELD_HEIGHT - 1
    assert ui._row_group(0, 'wall').order > upper_last


def test_the_sprite_ui_draws_floors_with_the_shared_floor_view_method():
    # The sprite terrain's own _draw_floor (one floor cell) must not hide it.
    from arlq.sprites.sprite_funcs import SpriteUI
    from arlq.sprites.sprite_terrain import SpriteTerrainMixin

    assert '_draw_floor_view' not in SpriteTerrainMixin.__dict__
    assert SpriteUI._draw_floor_view.__qualname__ == 'SpriteUI._draw_floor_view'


def test_sprite_seam_stair_stays_in_its_cell_below_the_upper_floor():
    from arlq.sprites import sprite_terrain

    ui = _sprite_ui(1000)
    image = SimpleNamespace(
        width=60, height=60,
        get_region=lambda x, y, w, h: SimpleNamespace(width=w, height=h, region=(x, y, w, h)))
    ui.map_mode = False
    ui.batch = None
    ui._terrain_images = {"seam-up": image}
    ui._terrain_region = lambda char, image, sides, side_pixels: image
    ui._open_floor = lambda x, y: False
    ui._cur_torched = [[1] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
    ui._row_groups = {}
    drawn = []
    ui._draw_bounded_object = lambda left, width, signature, factory: drawn.append(signature)
    ui._set_drawable_attribute = lambda *args: None

    ui._draw_terrain((3, 0), 'seam-up', 'column')
    ui._floor_pair_window, ui._origin_rows = True, d.FIELD_HEIGHT - 1
    ui._draw_terrain((3, 0), 'seam-up', 'column')
    overhang = sprite_terrain.TERRAIN_OVERHANG['seam-up']
    # signature: ('terrain-cell', x, y, id(image), bottom, scale_x, scale_y, ...)
    assert drawn[0][6] == pytest.approx((1 + overhang) * ui.cell_size_y / 60)
    assert drawn[1][6] == pytest.approx(ui.cell_size_y / round(60 / (1 + overhang)))


@pytest.mark.parametrize("offset", [-1, 0, 5])
def test_stage9_sprite_draws_one_body_across_both_floors(offset, monkeypatch):
    from arlq.sprites.sprite_funcs import SpriteUI

    session = GameSession(9, seed_str="pair-sprite")
    session.floor_pair_view = True
    session.juggernaut.position = (12, SHARED + offset)
    ui = SpriteUI.__new__(SpriteUI)
    ui._initialize_state()
    ui._edge_shade_bounds = ui._edge_shade_image = None
    ui._juggernaut_images = {"up": object()}
    bodies = []
    ui._draw_juggernaut = lambda pos, facing: bodies.append((pos[0], pos[1] + ui._origin_rows))
    ui._draw_juggernaut_route = lambda *args: None
    ui._draw_barricade_sites = lambda *args: None
    ui._draw_field_layers = lambda: None
    ui._set_edge_shade_field = lambda field: None
    monkeypatch.setattr(PygletUI, "_draw_floor_view", lambda self, **kwargs: None)
    view = session.view()
    ui._drawing_companion = True
    ui._origin_rows = SHARED
    ui._draw_floor_view(**view["companion"], skip_row=0)
    ui._drawing_companion = False
    ui._origin_rows = 0
    ui._draw_floor_view(**view)
    assert bodies == [session.juggernaut.position]
