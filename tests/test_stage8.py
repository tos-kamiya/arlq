"""Stage 8: Mason and Mini-Juggernaut tutorial rules, CLI and Pyglet rendering."""

from types import SimpleNamespace

from blessed import Terminal

from arlq import defs as d
from arlq import stage8
from arlq.blessed_funcs import BlessedUI
from arlq.game_session import GameSession
from arlq.pyglet_funcs import PygletUI
from arlq.sprites.sprite_funcs import SpriteUI
from arlq.utils import rand


def test_stage8_layout_and_spawn_constraints():
    rand.set_seed(42)
    floors, player, state = stage8.build()
    assert len(floors) == 1
    floor = floors[0]
    field = floor.field
    assert len(field) == d.FIELD_HEIGHT and all(len(row) == d.FIELD_WIDTH for row in field)
    assert (player.x, player.y) == stage8.START_PLAYER
    assert field[player.y][player.x] == d.CHAR_FLOOR

    # North edge (y == 0) is open floor inside the arena; south wall is solid.
    for x in range(stage8.X_OFFSET + 1, stage8.X_OFFSET + stage8.ARENA_WIDTH - 1):
        assert field[0][x] == d.CHAR_FLOOR
        assert field[stage8.SOUTH_Y][x] == d.CHAR_WALL
    # Partition openings: 4 upper, 2 lower.
    upper_open = [
        x for x in range(stage8.X_OFFSET + 1, stage8.X_OFFSET + stage8.ARENA_WIDTH - 1)
        if field[stage8.UPPER_Y][x] == d.CHAR_FLOOR
    ]
    lower_open = [
        x for x in range(stage8.X_OFFSET + 1, stage8.X_OFFSET + stage8.ARENA_WIDTH - 1)
        if field[stage8.LOWER_Y][x] == d.CHAR_FLOOR
    ]
    assert tuple(upper_open) == stage8.UPPER_XS
    assert tuple(lower_open) == stage8.LOWER_XS

    # Waiting Mason on floor and full arena visibility from turn 0.
    assert len(floor.entities) == 1
    mason = floor.entities[0]
    assert isinstance(mason, d.PartyMember) and mason.role == d.MEMBER_MASON
    assert (mason.x, mason.y) == stage8.START_MASON
    assert floor.seen[0][stage8.X_OFFSET] == 1
    assert floor.seen[stage8.SOUTH_Y][stage8.X_OFFSET] == 1
    assert floor.seen[stage8.SOUTH_Y + 1][stage8.X_OFFSET] == 0
    assert floor.seen[0][stage8.X_OFFSET - 1] == 0

    # Two Mini-Juggernauts spawned in the verified 2,930-pair set.
    assert len(stage8.valid_spawn_pairs()) == 2930
    assert len(state.juggernauts) == 2
    a, b = state.juggernauts[0].pos, state.juggernauts[1].pos
    assert (a, b) in stage8.valid_spawn_pairs() or (b, a) in stage8.valid_spawn_pairs()


def test_stage8_mason_join_and_barricade_toggle():
    rand.set_seed(1)
    session = GameSession(8, seed_str="1")
    assert session.view()["stage_roster"] == []
    assert session.view()["checkpoint"] is None
    assert not d.has_member(session.player, d.MEMBER_MASON)

    # Move two steps west from (M_x + 2, 6) onto Mason at (M_x, 6).
    assert (session.player.x, session.player.y) == (stage8.START_MASON[0] + 2, stage8.START_MASON[1])
    session.step((-1, 0))
    assert not d.has_member(session.player, d.MEMBER_MASON)
    res = session.step((-1, 0))
    assert d.has_member(session.player, d.MEMBER_MASON)
    assert res.stop_repeat is True
    assert session.floors[0].entities == []
    assert session.quit_check() is False

    # Move to lower-left opening L1 and verify build + remove toggle.
    l1 = stage8.OPENINGS[0]
    # Walk west then south onto L1.
    while session.player.x > l1[0]:
        session.step((-1, 0))
    session.step((0, 1))
    assert (session.player.x, session.player.y) == l1
    assert session.floors[0].field[l1[1]][l1[0]] == d.CHAR_BARRICADE
    assert session.floors[0].decor is not None
    assert session.floors[0].decor[l1[1]][l1[0]].startswith(f"{d.DECOR_BARRICADE_PREFIX}ew-")

    # Step off and back onto L1 to open the barricade.
    session.step((0, -1))
    assert session.floors[0].field[l1[1]][l1[0]] == d.CHAR_BARRICADE
    session.step((0, 1))
    assert session.floors[0].field[l1[1]][l1[0]] == d.CHAR_FLOOR
    assert session.floors[0].decor[l1[1]][l1[0]] == d.DECOR_NONE


def test_stage8_contain_lower_wins_and_escaped_loses():
    rand.set_seed(10)
    session = GameSession(8, seed_str="10")
    assert session.stage8 is not None
    # Place both N far south-west so sealing L1 then L2 easily contains both.
    session.stage8.juggernauts[0].pos = (stage8.X_OFFSET + 2, stage8.SOUTH_Y - 1)
    session.stage8.juggernauts[1].pos = (stage8.X_OFFSET + 6, stage8.SOUTH_Y - 1)

    # Recruit Mason (2 steps west).
    session.step((-1, 0))
    session.step((-1, 0))
    assert d.has_member(session.player, d.MEMBER_MASON)

    # Seal L1 then L2.
    l1, l2 = stage8.OPENINGS[0], stage8.OPENINGS[1]
    while session.player.x > l1[0]:
        session.step((-1, 0))
    session.step((0, 1))  # Build L1
    session.step((0, -1))
    while session.player.x < l2[0]:
        session.step((1, 0))
    session.step((0, 1))  # Build L2 -> immediate containment clear!

    assert session.phase == "game_over"
    assert session.outcome == "win"
    assert session.player.stage_won is True
    assert session.view()["cur_torched"] == stage8.visible_mask()

    # Now verify escape loss when an N reaches y == 0.
    rand.set_seed(10)
    lose_session = GameSession(8, seed_str="10")
    assert lose_session.stage8 is not None
    lose_session.stage8.juggernauts[0].pos = (stage8.UPPER_XS[0], 1)
    lose_session.step((1, 0))
    assert lose_session.phase == "playing"
    lose_session.step((1, 0))  # Turn 2 -> N moves from y=1 to y=0!
    assert lose_session.phase == "game_over"
    assert lose_session.outcome == "lose"
    assert lose_session.stage8.escaped is True
    assert lose_session.view()["cur_torched"] == stage8.visible_mask()


def test_stage8_no_combat_and_juggernaut_turn_back():
    rand.set_seed(5)
    session = GameSession(8, seed_str="5")
    assert session.stage8 is not None
    px, py = session.player.x, session.player.y
    # Place an N directly to the east of the player: bumping does not move or fight.
    session.stage8.juggernauts[0].pos = (px + 1, py)
    session.stage8.juggernauts[1].pos = (stage8.X_OFFSET + 3, stage8.SOUTH_Y - 1)
    res = session.step((1, 0))
    assert (session.player.x, session.player.y) == (px, py)
    assert res.stop_repeat is True
    assert session.phase == "playing"

    # Place two Ns vertically stacked below L1; when the lower N tries to step
    # onto the upper N on a move turn, it turns back instead of overlapping.
    l1x, l1y = stage8.OPENINGS[0]
    session.stage8.juggernauts[0].pos = (l1x, l1y + 1)
    session.stage8.juggernauts[1].pos = (l1x, l1y + 2)
    # Block the north exit of jug[0] with the player so jug[0] stays put and jug[1] bumps it.
    session.player.x, session.player.y = (l1x, l1y)
    session.turn = 1
    outcome = session.stage8.step(session.floors[0], session.player, (0, -1), 2)
    assert session.stage8.juggernauts[0].pos != session.stage8.juggernauts[1].pos
    assert outcome is not None


def test_stage8_intro_field_and_blessed_skit(monkeypatch, capsys):
    class FixedTerminal(Terminal):
        height = 24
        width = 80

    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    intro = session.stage8_intro()
    assert intro is not None
    before_view, after_view, machine_pos, breached = intro
    assert machine_pos == stage8.MACHINE_POS
    assert set(breached) == {
        (stage8.LOWER_XS[0], stage8.LOWER_Y),
        (stage8.LOWER_XS[1], stage8.LOWER_Y),
        (stage8.UPPER_XS[1], stage8.UPPER_Y),
        (stage8.UPPER_XS[2], stage8.UPPER_Y),
    }
    # Before explosion: outer upper openings are open; breached walls are still solid.
    before_field = before_view["field"]
    assert before_field[stage8.UPPER_Y][stage8.UPPER_XS[0]] == d.CHAR_FLOOR
    assert before_field[stage8.UPPER_Y][stage8.UPPER_XS[3]] == d.CHAR_FLOOR
    for bx, by in breached:
        assert before_field[by][bx] == d.CHAR_WALL
    assert before_view["juggernaut_route"] == ()
    mx, my = stage8.MACHINE_POS
    assert before_view["decor"][my][mx] == d.DECOR_NONE
    assert after_view["decor"][my][mx].startswith(d.DECOR_RUBBLE_PREFIX)
    assert (stage8.MACHINE_POS, ":") in after_view["barricade_glyphs"]

    # Play the opening skit in BlessedUI with sleep mocked out.
    monkeypatch.setattr("arlq.blessed_map.time.sleep", lambda _s: None)
    monkeypatch.setattr("arlq.blessed_funcs.time.sleep", lambda _s: None)
    ui = BlessedUI(FixedTerminal(kind="xterm-256color", force_styling=True))
    monkeypatch.setattr(ui, "_discard_pending_keys", lambda: None)
    braille_calls = []
    monkeypatch.setattr(ui, "_draw_braille_effect", lambda *a: braille_calls.append(a))
    ui.present_stage8_intro(*intro)
    assert braille_calls == []
    rendered = capsys.readouterr().out
    assert "R" in rendered
    assert "[" in rendered and "]" in rendered
    assert "*" in rendered
    assert ":" in rendered
    assert "@" in rendered
    assert "M" in rendered
    assert "N" in rendered
    assert "ST: 8" in rendered
    assert "+" not in rendered

    flee_path = stage8.researcher_flee_path()
    assert stage8.RESEARCHER_START == (stage8.MACHINE_POS[0] - 4, stage8.MACHINE_POS[1])
    assert (stage8.UPPER_XS[0], stage8.UPPER_Y) in flee_path
    assert flee_path[-1] == (stage8.UPPER_XS[0], 0)


def _pyglet_ui():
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
    ui._closed = False
    ui._clear_drawables = lambda: None
    ui._flip = lambda: None
    ui._pump = lambda: None
    ui._draw_object = lambda key, factory: SimpleNamespace(color=(0, 0, 0))
    ui._draw_text = lambda *args, **kwargs: None
    ui._draw_rect = lambda *args, **kwargs: None
    ui._text_width = lambda *args, **kwargs: 10
    ui._draw_floor_label_panel = lambda *args: None
    ui._draw_strength_column = lambda *args: None
    ui.draw_status_bar = lambda *args: None
    frames = []
    current = {"texts": [], "dots": []}

    def draw_text(pos, text, color, *args, **kwargs):
        current["texts"].append((pos, text))

    def draw_cell_dot(pos, color, kind):
        current["dots"].append((pos, kind))

    def flip():
        frames.append({"texts": list(current["texts"]), "dots": list(current["dots"])})
        current["texts"].clear()
        current["dots"].clear()

    ui._draw_text = draw_text
    ui._draw_cell_dot = draw_cell_dot
    ui._flip = flip
    return ui, frames


def test_stage8_pyglet_draw_and_intro_skit(monkeypatch):
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    intro = session.stage8_intro()
    assert intro is not None

    ui, frames = _pyglet_ui()
    ui.draw_stage(**session.view())
    assert len(frames) == 1
    initial_texts = frames[0]["texts"]
    initial_dots = frames[0]["dots"]
    assert (stage8.START_PLAYER, "@") in initial_texts
    assert (stage8.START_MASON, "M") in initial_texts
    assert (stage8.MACHINE_POS, ":") in initial_texts
    assert len([t for t in initial_texts if t[1] == "N"]) == 2
    assert all(text != "+" for _, text in initial_texts)
    assert any(kind == "barricade_site" for _, kind in initial_dots)

    frames.clear()
    now = [0.0]
    monkeypatch.setattr("arlq.pyglet_funcs.time.monotonic", lambda: now[0])
    monkeypatch.setattr(
        "arlq.pyglet_funcs.time.sleep",
        lambda s: now.__setitem__(0, now[0] + max(s, 0.0) + 1e-6),
    )
    ui._key_queue = [123]
    ui.present_stage8_intro(*intro)

    assert ui._stage8_intro_cells == ()
    assert ui._key_queue == []
    # Expect all intro frames plus the final post-explosion draw_stage.
    phases = stage8.intro_phases(stage8.MACHINE_POS, stage8.BREACHED_OPENINGS)
    expected_intro_frames = sum(len(phase_frames) for _, phase_frames in phases)
    assert len(frames) == expected_intro_frames + 1

    all_texts = [item for frame in frames[:-1] for item in frame["texts"]]
    mx, my = stage8.MACHINE_POS
    assert ((mx - 1, my), "[") in all_texts
    assert ((mx, my), "=") in all_texts
    assert ((mx + 1, my), "]") in all_texts
    assert ((mx, my), "!") in all_texts
    r_positions = {pos for pos, text in all_texts if text == "R"}
    assert set(stage8.researcher_flee_path()).issubset(r_positions)
    star_positions = {pos for pos, text in all_texts if text == "*"}
    assert set(stage8.BREACHED_OPENINGS).issubset(star_positions)

    # Final frame shows the post-explosion stage with rubble ':' and no lingering intro glyphs.
    final_texts = frames[-1]["texts"]
    assert (stage8.MACHINE_POS, ":") in final_texts
    assert all(text != "R" for _, text in final_texts)


def test_stage8_pyglet_intro_skipped_when_disabled():
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    intro = session.stage8_intro()
    assert intro is not None

    ui, frames = _pyglet_ui()
    ui.combat_effect_seconds = 0
    ui.present_stage8_intro(*intro)
    assert frames == []
    assert ui._stage8_intro_cells == ()


def _sprite_ui():
    ui = SpriteUI.__new__(SpriteUI)
    ui._initialize_state()
    ui._stage_assets_ready = True
    ui._member_variants = {"M": "mason-f"}
    ui._member_skins = {"M": "l"}
    ui._dungeon_core_images = {"small": SimpleNamespace(width=100, height=100)}
    ui._floor_images = None
    ui._wall_images = None
    ui._terrain_images = {}
    ui._theme_images = {}
    ui._mark_images = {}
    ui._row_groups = {}
    ui._floor_group = None
    ui._wall_tints = {}
    ui._draw_tile = lambda *args, **kwargs: None
    ui.field_width, ui.field_height = d.FIELD_WIDTH, d.FIELD_HEIGHT
    ui._set_scaled_dimensions()
    ui.window = SimpleNamespace(
        fullscreen=False, screen=SimpleNamespace(height=2000),
        set_size=lambda width, height: None, dispatch_events=lambda: None,
    )
    ui.map_mode = False
    ui._menu_active = True
    ui._closed = False
    ui._drawing_hud = False
    ui._clear_drawables = lambda: None
    ui._pump = lambda: None
    ui._draw_line = lambda *args, **kwargs: None
    ui._draw_object = lambda key, factory: SimpleNamespace(color=(0, 0, 0))
    ui._draw_bounded_object = lambda left, width, key, factory: SimpleNamespace(color=(0, 0, 0))
    ui._draw_rect = lambda *args, **kwargs: None
    ui._text_width = lambda *args, **kwargs: 10
    ui._draw_floor_label_panel = lambda *args: None
    ui._draw_strength_column = lambda *args: None
    ui.draw_status_bar = lambda *args: None
    ui._draw_juggernaut_route = lambda field, skip_row=None: None
    ui._draw_barricade_sites = lambda torched, show_all, skip_row=None: None
    ui._set_edge_shade_field = lambda field: None

    frames = []
    current = {"texts": [], "rects": [], "cores": []}

    def draw_text(pos, text, color, *args, **kwargs):
        current["texts"].append(((round(pos[0]), round(pos[1])), text))

    def draw_rect(*args, **kwargs):
        current["rects"].append(args)

    def draw_dungeon_core(pos):
        current["cores"].append(pos)

    def flip():
        frames.append({
            "texts": list(current["texts"]),
            "rects": list(current["rects"]),
            "cores": list(current["cores"]),
        })
        current["texts"].clear()
        current["rects"].clear()
        current["cores"].clear()

    ui._draw_text = draw_text
    ui._draw_rect = draw_rect
    ui._draw_dungeon_core = draw_dungeon_core
    ui._flip = flip
    return ui, frames


def test_stage8_sprite_draw_and_aa_intro_skit(monkeypatch):
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    intro = session.stage8_intro()
    assert intro is not None

    ui, frames = _sprite_ui()
    ui.draw_stage(**session.view())
    assert len(frames) == 1
    initial_texts = frames[0]["texts"]
    expected_n = {pt for pt, _ in session.stage8.glyphs()}
    assert {pos for pos, text in initial_texts if text == "N"} == expected_n
    assert frames[0]["cores"] == []

    frames.clear()
    now = [0.0]
    monkeypatch.setattr("arlq.pyglet_funcs.time.monotonic", lambda: now[0])
    monkeypatch.setattr(
        "arlq.pyglet_funcs.time.sleep",
        lambda s: now.__setitem__(0, now[0] + max(s, 0.0) + 1e-6),
    )
    ui._key_queue = [456]
    ui.present_stage8_intro(*intro)

    assert ui._stage8_intro_cells == ()
    assert ui._key_queue == []
    phases = stage8.intro_phases(stage8.MACHINE_POS, stage8.BREACHED_OPENINGS)
    expected_intro_frames = sum(len(phase_frames) for _, phase_frames in phases)
    assert len(frames) == expected_intro_frames + 1

    all_intro_texts = [item for frame in frames[:-1] for item in frame["texts"]]
    mx, my = stage8.MACHINE_POS
    assert ((mx - 1, my), "[") in all_intro_texts
    assert ((mx, my), "=") in all_intro_texts
    assert ((mx + 1, my), "]") in all_intro_texts
    assert ((mx, my), "!") in all_intro_texts
    r_positions = {pos for pos, text in all_intro_texts if text == "R"}
    assert set(stage8.researcher_flee_path()).issubset(r_positions)
    star_positions = {pos for pos, text in all_intro_texts if text == "*"}
    assert set(stage8.BREACHED_OPENINGS).issubset(star_positions)
    # '*' in Stage 8's AA skit must never trigger Stage 6's Dungeon Core sprite.
    assert all(frame["cores"] == [] for frame in frames)

    # Final post-explosion frame keeps the two Mini-Juggernauts and clears 'R'.
    final_texts = frames[-1]["texts"]
    assert {pos for pos, text in final_texts if text == "N"} == expected_n
    assert all(text != "R" for _, text in final_texts)


def test_stage8_mini_juggernaut_facings():
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    state = session.stage8
    field = session.floors[0].field
    bodies = state.bodies(field)
    assert [pos for pos, _ in bodies] == [jug.pos for jug in state.juggernauts]
    route_steps = []
    for jug in state.juggernauts:
        path = state._bfs_to_north(field, jug.pos)
        route_steps.append((path[0][0] - jug.pos[0], path[0][1] - jug.pos[1]))
    assert [facing for _, facing in bodies] == [stage8.FACINGS[s] for s in route_steps]
    assert session.view()["mini_juggernauts"] == bodies

    # Sealed in with no route north, a Mini-Juggernaut faces up.
    for x in stage8.LOWER_XS:
        field[stage8.LOWER_Y][x] = d.CHAR_BARRICADE
    assert all(facing == "up" for _, facing in state.bodies(field))


def test_stage8_sprite_draws_mini_juggernaut_images():
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    ui, frames = _sprite_ui()
    ui._mini_juggernaut_images = {"down": SimpleNamespace(width=10, height=10)}
    drawn = []
    ui._draw_mini_juggernaut = lambda pos, facing: drawn.append((pos, facing))
    ui.draw_stage(**session.view())
    assert drawn == list(session.stage8.bodies(session.floors[0].field))
    assert all(text != "N" for _, text in frames[0]["texts"])


def test_stage8_sprite_draws_intro_device_and_researcher_images():
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    before_view, _, machine_pos, breached = session.stage8_intro()
    ui, frames = _sprite_ui()
    ui._lab_device_images = {
        stage: SimpleNamespace(width=10, height=10) for stage in ("idle", "heat", "critical")
    }
    ui._sprite_images.update({key: object() for key in (
        "researcher", "researcher left", "researcher right", "researcher up")})
    devices, researchers = [], []
    ui._draw_lab_device = lambda pos, stage: devices.append((pos, stage))
    ui._draw_sprite = lambda pos, key, color, **kwargs: researchers.append((pos, key))
    mx, my = machine_pos
    rx, ry = stage8.RESEARCHER_START
    phases = stage8.intro_phases(machine_pos, breached)
    warmup = phases[0][1]
    flee = phases[1][1]
    for cells in (*warmup, flee[-1], phases[2][1][0]):
        ui._stage8_intro_cells = cells
        ui.draw_stage(**before_view)
    # The device over its three cells at each warm-up stage, then critical
    # while the researcher flees, and gone once it blows up.
    assert devices == [((mx - 1, my), "idle"), ((mx - 1, my), "heat"),
                       ((mx - 1, my), "critical"), ((mx - 1, my), "critical")]
    # The researcher faces the device at his post, then runs north at the end.
    assert researchers[:3] == [((rx, ry), "researcher right")] * 3
    assert researchers[3] == (stage8.researcher_flee_path()[-1], "researcher up")
    assert len(researchers) == 4
    texts = [text for frame in frames for _, text in frame["texts"]]
    assert not {"[", "]", "=", "!", "R"} & set(texts)


def test_stage8_researcher_faces_the_way_he_flees():
    rx, ry = stage8.RESEARCHER_START
    assert SpriteUI._researcher_facing((rx, ry)) == "right"
    assert SpriteUI._researcher_facing((rx - 2, ry)) == "left"
    assert SpriteUI._researcher_facing((rx - 2, ry - 1)) == "up"


def test_stage8_lower_partition_is_cage_bars_decor():
    rand.set_seed(42)
    session = GameSession(8, seed_str="42")
    floor = session.floors[0]
    inner = range(stage8.X_OFFSET + 1, stage8.X_OFFSET + stage8.ARENA_WIDTH - 1)
    assert all(floor.decor[stage8.LOWER_Y][x] == d.DECOR_CAGE_BARS for x in inner)
    # Still walls but for the openings the explosion breached.
    assert all(floor.field[stage8.LOWER_Y][x] == d.CHAR_WALL
               for x in inner if x not in stage8.LOWER_XS)
    assert all(floor.decor[stage8.UPPER_Y][x] != d.DECOR_CAGE_BARS for x in inner)
