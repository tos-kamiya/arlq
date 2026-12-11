"""arlq (Pyglet) Stage 9: drawn as the terminal draws it."""

from types import SimpleNamespace

from pyglet.window import key as pgkey

from arlq import defs as d
from arlq import stage9
from arlq.game_session import GameSession
from arlq.pyglet_funcs import PygletUI


def _ui():
    ui = PygletUI.__new__(PygletUI)
    ui._initialize_state()
    ui.field_width, ui.field_height = d.FIELD_WIDTH, d.FIELD_HEIGHT
    ui._set_scaled_dimensions()
    ui.window = SimpleNamespace(
        fullscreen=False, screen=SimpleNamespace(height=2000),
        set_size=lambda width, height: None, dispatch_events=lambda: None,
    )
    ui.map_mode = False
    ui._menu_active = True
    ui._clear_drawables = lambda: None
    ui._flip = lambda: None
    ui._draw_object = lambda key, factory: SimpleNamespace(color=(0, 0, 0))
    ui._draw_text = lambda *args, **kwargs: None
    ui._draw_rect = lambda *args, **kwargs: None
    ui._text_width = lambda *args, **kwargs: 10
    ui._draw_floor_label_panel = lambda *args: None
    ui._draw_strength_column = lambda *args: None
    ui.draw_status_bar = lambda *args: None
    texts, dots = [], []
    ui._draw_field_text = (lambda pos, text, color, bold=False, group=None:
                           texts.append((pos, text)))
    ui._draw_cell_dot = lambda pos, color, kind: dots.append((pos, kind))
    return ui, texts, dots


def test_the_juggernaut_is_drawn_on_its_floor():
    ui, texts, _ = _ui()
    session = GameSession(9, seed_str="12345")
    view = session.view(stage9.floor_index(session.juggernaut.position))

    ui.draw_stage(**view)

    expected = {point for point, _ in view["juggernaut_glyphs"]}
    assert expected
    assert {pos for pos, text in texts if text == "N"} == expected


def test_route_sites_rubble_and_barricades_are_drawn():
    ui, texts, dots = _ui()
    field = [[d.CHAR_FLOOR] * 6 for _ in range(3)]
    field[2][5] = d.CHAR_BARRICADE
    torched = [[1] * 6 for _ in range(3)]

    ui._draw_stage9_terrain(
        field, torched, False, None,
        juggernaut_route=((1, 0), (2, 0), (3, 0)),
        barricade_glyphs=(((2, 0), "."), ((4, 1), "."), ((3, 0), stage9.RUBBLE)),
    )

    assert sorted(dots) == [((1, 0), "juggernaut_route"), ((2, 0), "barricade_site"),
                            ((4, 1), "barricade_site")]
    assert sorted(texts) == [((3, 0), stage9.RUBBLE), ((5, 2), d.CHAR_BARRICADE)]


def test_v_switches_the_view_only_in_stage_9():
    for stage_num, expected in ((9, "v"), (8, (0, 0)), (7, (0, 0))):
        ui, _, _ = _ui()
        ui._path_stage_draw = {"stage_num": stage_num}
        ui._pump = lambda: None
        ui._closed = False
        ui._key_queue = [pgkey.V, pgkey.M]
        assert ui.input_direction() == expected


def test_the_party_is_labelled_with_the_knights_count_as_in_the_terminal():
    ui, _, _ = _ui()
    drawn = []
    ui._draw_member = lambda glyph: drawn.append(glyph.char)
    session = GameSession(9, seed_str="12345")
    player = session.player
    for count, label in ((1, "IKM"), (3, "IK3M")):
        roles = ([d.MEMBER_IRIS_V3] + [d.MEMBER_KNIGHT] * count + [d.MEMBER_MASON])
        # Each member one cell further along the trail.
        player.members = [d.PartyMember(player.x - 1 - i, player.y, role, origin_floor=0)
                          for i, role in enumerate(roles)]
        drawn.clear()
        ui.draw_stage(**session.view())
        assert "".join(drawn) == label


def test_a_checkpoint_on_a_shared_edge_stair_is_drawn_in_place_of_the_stair():
    ui, texts, _ = _ui()
    session = GameSession(9, seed_str="12345")
    view = session.view()
    stair = session.floors[0].down_stairs[0]
    x, y = stair
    view["torched"][y][x] = 1
    view["checkpoint"] = stair

    ui.draw_stage(**view)

    assert [text for pos, text in texts if pos == stair] == ["+"]
