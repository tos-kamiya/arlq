"""Stage 8: Mason and Mini-Juggernaut tutorial rules and CLI rendering."""

from blessed import Terminal

from arlq import defs as d
from arlq import stage8
from arlq.blessed_funcs import BlessedUI
from arlq.game_session import GameSession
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

    # Step off and back onto L1 to open the barricade.
    session.step((0, -1))
    assert session.floors[0].field[l1[1]][l1[0]] == d.CHAR_BARRICADE
    session.step((0, 1))
    assert session.floors[0].field[l1[1]][l1[0]] == d.CHAR_FLOOR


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
