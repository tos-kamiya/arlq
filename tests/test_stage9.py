from collections import Counter, deque

import pytest

from arlq import defs as d
from arlq import game_engine, i18n, stage7, stage9, stage56
from arlq.utils import rand
from arlq.game_events import Combat, Hurled, MemberJoined, PlayerRespawned
from arlq.game_session import GameSession
from arlq.stage_types import Floor
from arlq.trace import TraceRecorder


def test_juggernaut_route_shows_only_rooms_seen_on_the_displayed_floor():
    session = GameSession(9, seed_str="12345")
    # Terrain knowledge can be granted independently of player visibility.
    for floor in session.floors:
        for row in floor.seen:
            row[:] = [1] * len(row)
    assert not session.view(3)["juggernaut_route"]

    field = stage9.terrain(session.floors)
    rooms = {(x, y) for x in range(d.TILE_NUM_X) for y in range(d.TILE_NUM_Y)}
    all_seen = {index: rooms.copy() for index in range(len(session.floors))}
    forecast = stage9.route_on_floor(session.juggernaut, 1, field, all_seen)
    x, y = next(point for point in forecast if not stage9._room_boundary(point))
    session.floor[0] = session.player.current_floor = 1
    session.player.x, session.player.y = x, y
    assert not session.view(1)["juggernaut_route"]
    assert stage9.tile_at((x, y)) in session.juggernaut_seen_rooms[1]

    session.floor[0] = session.player.current_floor = 0
    session.player.x, session.player.y = stage9.START_PLAYER
    session.juggernaut_seen_rooms.update({2: all_seen[2], 3: all_seen[3]})
    assert (x, y) in session.view(1)["juggernaut_route"]
    session.juggernaut_seen_rooms[2].clear()
    assert not session.view(1)["juggernaut_route"]
    assert session.view(3)["juggernaut_route"]


@pytest.mark.parametrize(("step", "facing"), [
    ((0, 1), "down"), ((0, -1), "up"), ((-1, 0), "left"), ((1, 0), "right"),
])
def test_juggernaut_body_faces_its_next_step(step, facing):
    session = GameSession(9, seed_str="12345")
    juggernaut = session.juggernaut
    x, y = juggernaut.position
    floor = stage9.floor_index(juggernaut.position)
    juggernaut.route = deque([(x + step[0], y + step[1])])
    view = session.view(floor)
    assert view["juggernaut_body"] == ((x, y - floor * stage9.FLOOR_STRIDE), facing)
    # Breaking the wall in that step's way keeps the facing.
    juggernaut.breaking = [(x + step[0], y + step[1])]
    assert stage9.facing(juggernaut) == facing
    juggernaut.route.clear()
    assert stage9.facing(juggernaut) == "up"
    # Not on the floor shown: no body.
    other = 0 if floor else 1
    assert stage9.body(juggernaut, other) is None


def test_stage9_has_four_floors_and_lp_suppliers_spawn_alone():
    floors, player, juggernaut = stage9.build()
    assert len(floors) == 4
    assert stage9.floor_index(juggernaut.position) == 3
    assert tuple(glyph for _, glyph in stage9.glyphs(juggernaut, 3)) == ("N", "N", "N", "N")
    assert len(floors[-1].up_stairs) == 4
    assert player.iris.rations == 3

    for index, floor in enumerate(floors):
        monsters = [entity for entity in floor.entities if isinstance(entity, d.Monster)]
        assert monsters
        assert [monster.empowered for monster in monsters if monster.tribe.char == "c"] == [1, 1]
        assert [monster.empowered for monster in monsters if monster.tribe.char == "i"] == [1] * 4
        assert [monster.empowered for monster in monsters if monster.tribe.char == "k"] == (
            [1], [1, 1, 2], [1, 2, 2], [2, 2, 2]
        )[index]
        assert [monster.empowered for monster in monsters if monster.tribe.char == "w"] == (
            [1, 1] if index == 2 else []
        )
        assert [monster.empowered for monster in monsters if monster.tribe.char == "h"] == (
            [2, 2, 2, 2], [2, 2, 3, 3], [3, 3, 3, 3], [3, 3, 3, 3]
        )[index]
        assert sum(isinstance(entity, d.Fairy) and entity.tribe.char == d.CHAR_PEGASUS
                   for entity in floor.entities) == 2
        for char, count in (("b", (4, 3, 3, 3)[index]), ("d", (4, 4, 4, 3)[index])):
            assert [monster.empowered for monster in monsters if monster.tribe.char == char] == [1] * count
        for monster in monsters:
            party = stage56.monster_party(floor, monster, stage9_parties=True)
            if monster.tribe.char in ("b", "c", "d", "h", "k", "V") or (index == 0 and monster.tribe.char == "a"):
                assert party == [monster]
            else:
                assert len(party) <= 3
                assert all(member.tribe.char == monster.tribe.char for member in party)


@pytest.mark.parametrize(("char", "horizontal_step"), [("a", 0), ("k", 1)])
def test_stage9_respawn_can_spawn_next_to_same_species_of_another_rank(monkeypatch, char, horizontal_step):
    session = GameSession(9)
    existing = d.Monster(3, 3, d.CHAR_TO_MONSTER_TRIBE[char], 1)
    floor = Floor(
        field=[[d.CHAR_FLOOR] * 7 for _ in range(7)],
        entities=[existing], seen=[[0] * 7 for _ in range(7)],
        up=(0, 0), down=(0, 0), island=None,
    )
    session.floors[1] = floor
    monkeypatch.setattr(d, "STAGE9_PARTY_JOIN_PERCENT", 100)
    queue = Counter({(1, f"{char}2"): 1})

    game_engine._process_respawn_queue(
        session.floors, session.player, session.floor, queue,
        d.MARKSMAN_RESPAWN_INTERVAL, stage_num=9,
    )

    assert queue[(1, f"{char}2")] == 0
    spawned = floor.entities[-1]
    assert (abs(spawned.x - existing.x), abs(spawned.y - existing.y)) == (horizontal_step, 1)
    party = stage56.monster_party(floor, existing, stage9_parties=True)
    if char == "k":
        assert party == [existing]
        assert stage56.monster_party(floor, spawned, stage9_parties=True) == [spawned]
    else:
        assert sorted(monster.empowered for monster in party) == [1, 2]


def test_stage9_marksmen_never_spawn_as_a_diagonal_group_of_three(monkeypatch):
    tribe = d.CHAR_TO_MONSTER_TRIBE["k"]
    pair = [d.Monster(5, 5, tribe, 1), d.Monster(6, 6, tribe, 1)]
    floor = Floor(
        field=[[d.CHAR_FLOOR] * 12 for _ in range(12)],
        entities=list(pair), seen=[[0] * 12 for _ in range(12)],
        up=(0, 0), down=(0, 0), island=None,
    )
    monkeypatch.setattr(d, "STAGE9_PARTY_JOIN_PERCENT", 100)

    assert stage9._party_spawn_point(floor, "k", set()) is None


def test_stage9_scattered_monsters_have_distinct_lower_floors():
    floors, _, _ = stage9.build()
    placements = [
        (entity.tribe.char, entity.empowered, index)
        for index, floor in enumerate(floors)
        for entity in floor.entities
        if isinstance(entity, d.Monster) and entity.tribe.char in ("e", "m", "V")
    ]
    assert sorted((char, rank) for char, rank, _ in placements) == [("e", 1), ("m", 1)]
    assert len({index for _, _, index in placements}) == 2
    assert all(index >= 1 for _, _, index in placements)


def test_stage9_places_two_extra_rare_amoebas():
    for seed in range(20):
        rand.set_seed(seed)
        floors, _, _ = stage9.build()
        counts = [
            sum(isinstance(e, d.Monster) and e.tribe.char == "A" for e in floor.entities)
            for floor in floors
        ]
        assert sum(counts) == stage9.FLOOR_COUNT + d.STAGE9_EXTRA_RARE_AMOEBAS
        assert all(count >= 1 for count in counts)


def test_stage9_hurlhorn_uses_shared_throw():
    session = GameSession(9)
    floor = session.floors[0]
    floor.field[6][4:8] = [d.CHAR_FLOOR] * 3 + [d.CHAR_WALL]
    floor.entities = [d.Monster(5, 6, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)]
    session.player.x, session.player.y = (4, 6)
    lp = session.player.lp

    result = session.step((1, 0))

    assert any(isinstance(event, Hurled) for event in result.events)
    assert (session.player.x, session.player.y) == (6, 6)
    assert session.player.lp == lp - d.HURLHORN_LP_DAMAGE - 1


@pytest.mark.parametrize("row_offset", [0, 1])
def test_stage9_hurlhorn_throw_stops_before_juggernaut(row_offset):
    session = GameSession(9)
    floor = session.floors[0]
    y = 6 + row_offset
    floor.field[y][4:13] = [d.CHAR_FLOOR] * 8 + [d.CHAR_WALL]
    floor.entities = [d.Monster(5, y, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)]
    session.juggernaut.position = (8, 6)
    session.player.x, session.player.y = (4, y)
    lp = session.player.lp

    result = session.step((1, 0))

    assert [event for event in result.events if isinstance(event, Hurled)] == [
        Hurled(0, (4, y), (7, y))
    ]
    assert (session.player.x, session.player.y) == (7, y)
    assert session.player.lp == lp - d.HURLHORN_LP_DAMAGE - 1


def test_stage9_hurlhorn_throw_blocked_immediately_by_juggernaut():
    session = GameSession(9)
    floor = session.floors[0]
    floor.field[6][4:12] = [d.CHAR_FLOOR] * 7 + [d.CHAR_WALL]
    floor.entities = [d.Monster(5, 6, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)]
    session.juggernaut.position = (6, 6)
    session.player.x, session.player.y = (4, 6)
    lp = session.player.lp

    result = session.step((1, 0))

    assert not any(isinstance(event, Hurled) for event in result.events)
    assert (session.player.x, session.player.y) == (4, 6)
    assert session.player.lp == lp - d.HURLHORN_LP_DAMAGE - 1


@pytest.mark.parametrize("rank", [2, 3])
def test_hurlhorn_placement_prefers_the_stage_axis(rank):
    field = [[d.CHAR_WALL] * d.FIELD_WIDTH for _ in range(d.FIELD_HEIGHT)]
    for offset in range(2, 17):
        field[2][offset] = d.CHAR_FLOOR
        field[offset][25] = d.CHAR_FLOOR
    floor = Floor(field, [], [[0] * d.FIELD_WIDTH for _ in field], (0, 0), (0, 0), None)

    stage7._place_hurlhorns(floor, 1, set())
    assert floor.entities[0].x == 25

    floor.entities.clear()
    stage7._place_hurlhorns(floor, 1, set(), axis=(1, 0))
    assert floor.entities[0].y == 2 and floor.entities[0].x != 25

    floor.entities.clear()
    player = d.Player(20, 19, 1, 100)
    queue = Counter({(0, f"h{rank}"): 1})
    game_engine._process_respawn_queue(
        [floor], player, [0], queue, d.MONSTER_RESPAWN_INTERVAL, stage_num=9,
    )
    assert floor.entities[0].y == 2 and floor.entities[0].x != 25
    assert floor.entities[0].empowered == rank


def test_stage9_iris_returns_to_bridgehead_after_vortex_and_can_refill():
    session = GameSession(9)
    home = session.floors[0]
    player = session.player
    iris = player.iris
    assert iris is not None
    vortex_floor = 1
    lower = session.floors[vortex_floor]
    vortex = d.Monster(5, 5, d.CHAR_TO_MONSTER_TRIBE["V"], empowered=2)
    lower.entities = [vortex]
    lower.field[vortex.y][vortex.x - 1:vortex.x + 1] = [d.CHAR_FLOOR] * 2
    session.floor[0] = player.current_floor = vortex_floor
    player.x, player.y = (vortex.x - 1, vortex.y)
    player.level = 100
    iris.rations = 0

    session.step((1, 0))
    assert iris not in player.members and iris in lower.entities

    stair_x, _ = next((x, y) for x, y in lower.up_stairs if (x, 1) != (iris.x, iris.y))
    player.x, player.y = (stair_x, 1)
    session.step((0, -1))
    assert session.floor[0] == vortex_floor - 1
    assert iris not in lower.entities and iris in home.entities
    assert stage9.tile_at((iris.x, iris.y)) == stage9.tile_at(home.bridgehead)

    home.field[iris.y][iris.x - 1] = d.CHAR_FLOOR
    home.entities = [iris]
    session.floor[0] = player.current_floor = 0
    player.x, player.y = (iris.x - 1, iris.y)
    session.step((1, 0))
    assert iris in player.members

    base_x, base_y = home.bridgehead
    player.x, player.y = (base_x, base_y + 1)
    player.lp = 10
    session.step((0, -1))
    assert iris.rations == 3
    assert player.lp == d.BRIDGEHEAD_RECOVERY_LP


@pytest.mark.parametrize("juggernaut_moves", [False, True])
@pytest.mark.parametrize("wins", [False, True])
def test_juggernaut_contact_uses_fixed_attack_ignoring_overlapping_monsters(juggernaut_moves, wins):
    trace = TraceRecorder({"stage": 9})
    session = GameSession(9, trace=trace)
    juggernaut = session.juggernaut
    floor = session.floors[0]
    x, y = session.player.x + 1, session.player.y
    overlapping_at_step = d.Monster(x, y, d.CHAR_TO_MONSTER_TRIBE["b"])
    monsters = [
        overlapping_at_step,
        d.Monster(x + 1, y, d.CHAR_TO_MONSTER_TRIBE["a"], 2),
        d.Monster(x, y + 1, d.CHAR_TO_MONSTER_TRIBE["b"]),
    ]
    floor.entities[:] = [*monsters, d.Monster(x + 2, y + 1, d.CHAR_TO_MONSTER_TRIBE["w"])]
    for row in floor.field[y:y + 2]:
        row[x:x + 3] = [d.CHAR_FLOOR] * 3
    juggernaut.position = (x + int(juggernaut_moves), y)
    if juggernaut_moves:
        juggernaut.route.clear()
        juggernaut.route.append((x, y))
        juggernaut.next_turn = 1
        # Keep the stepped-on tile free when the Juggernaut is not covering it yet.
        floor.entities.remove(overlapping_at_step)
    expected = d.STAGE9_JUGGERNAUT_LEVEL
    session.player.level = expected if wins else expected - 1
    if not wins:
        session.player.item = d.ITEM_SPORES
    assert d.current_player_attack(session.player) == session.player.level
    lp = session.player.lp
    checkpoint = session.checkpoint[0]

    result = session.step((1, 0))

    if not juggernaut_moves:
        assert overlapping_at_step in floor.entities
    if wins:
        assert session.phase == "game_over"
        assert session.outcome == trace.outcome == "win"
        assert session.player.stage_won
        assert not session.player.treasure_collected
        assert not any(isinstance(entity, d.Treasure) for entity in floor.entities)
        assert not session.view().get("juggernaut_glyphs")
        assert result.stop_repeat
        assert any(isinstance(event, Combat) and event.won and event.boss_at == (x, y)
                   for event in result.events)
        assert trace.turns[-1]["world"][-1] == {"type": "juggernaut_defeated", "attack": expected}
    else:
        assert session.phase == "playing"
        assert str(expected) in result.message[1]
        assert result.stop_repeat
        assert (session.player.x, session.player.y) == checkpoint
        assert all((member.x, member.y) == checkpoint for member in session.player.members)
        assert session.player.lp == lp - d.LP_RESPAWN_COST - 1
        assert session.player.item is None
        assert floor.player_respawn_glow == checkpoint
        assert PlayerRespawned(0, (x, y), checkpoint) in result.events
        assert any(isinstance(event, Combat) and not event.won for event in result.events)
        assert trace.turns[-1]["player"]["position"] == list(checkpoint)
        assert trace.turns[-1]["world"][-1] == {
            "type": "juggernaut_respawn", "attack": expected, "respawn_to": list(checkpoint),
        }


def test_juggernaut_contact_skips_overlapping_hurlhorn_and_no_double_respawn():
    session = GameSession(9)
    juggernaut = session.juggernaut
    floor = session.floors[0]
    x, y = session.player.x + 1, session.player.y
    floor.field[y][x - 1:x + 3] = [d.CHAR_FLOOR] * 4
    hurlhorn = d.Monster(x, y, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)
    floor.entities[:] = [hurlhorn]
    juggernaut.position = (x, y)
    session.player.level = 10
    lp = session.player.lp

    result = session.step((1, 0))

    assert not any(isinstance(event, Hurled) for event in result.events)
    assert hurlhorn in floor.entities
    assert session.player.lp == lp - d.LP_RESPAWN_COST - 1
    assert (session.player.x, session.player.y) == session.checkpoint[0]

    # Losing to a non-Juggernaut monster when the checkpoint is covered does not
    # trigger a second Juggernaut respawn penalty in the same turn.
    session2 = GameSession(9)
    floor2 = session2.floors[0]
    px, py = session2.player.x, session2.player.y
    checkpoint2 = (px - 2, py)
    session2.checkpoint[0] = checkpoint2
    floor2.field[py][px - 2:px + 2] = [d.CHAR_FLOOR] * 4
    floor2.entities[:] = [d.Monster(px + 1, py, d.CHAR_TO_MONSTER_TRIBE["w"], empowered=3)]
    session2.juggernaut.position = checkpoint2
    session2.juggernaut.next_turn = 100
    session2.player.level = 1
    lp2 = session2.player.lp

    session2.step((1, 0))

    assert (session2.player.x, session2.player.y) == checkpoint2
    assert session2.player.lp == lp2 - d.LP_RESPAWN_COST - 1


def test_juggernaut_reaching_surface_commits_final_trace_turn():
    trace = TraceRecorder({"stage": 9})
    session = GameSession(9, trace=trace)
    juggernaut = session.juggernaut
    floor = session.floors[0]
    juggernaut.position = (10, 1)
    juggernaut.route.clear()
    juggernaut.route.append((10, 0))
    juggernaut.next_turn = 1
    floor.field[0][10:12] = [d.CHAR_FLOOR, d.CHAR_FLOOR]
    floor.field[1][10:12] = [d.CHAR_FLOOR, d.CHAR_FLOOR]
    floor.entities.clear()

    result = session.step((1, 0))

    assert result.consumed
    assert session.phase == "game_over"
    assert session.outcome == trace.outcome == "lose"
    data = trace.to_dict()
    assert len(data["turns"]) == data["final"]["turns"] == 1
    assert data["turns"][-1]["world"][-1] == {"type": "juggernaut_reached_surface"}


def test_stage9_repeat_movement_stops_before_juggernaut():
    session = GameSession(9)
    floor = session.floors[0]
    x, y = session.player.x + 1, session.player.y
    floor.field[y][x] = d.CHAR_FLOOR
    floor.entities.clear()
    session.juggernaut.position = (x, y)

    result = session.step((1, 0), repeat=True)

    assert not result.consumed
    assert result.stop_repeat
    assert (session.player.x, session.player.y) == (x - 1, y)


def test_stage9_respawn_avoids_juggernaut_and_bridgehead():
    session = GameSession(9)
    field = [[d.CHAR_WALL] * 9 for _ in range(9)]
    for y in range(1, 8):
        for x in range(1, 8):
            field[y][x] = d.CHAR_FLOOR
    floor = Floor(
        field=field, entities=[], seen=[[0] * 9 for _ in range(9)],
        up=(0, 0), down=(0, 0), island=None, bridgehead=(1, 1),
    )
    session.floors[0] = floor
    session.juggernaut.position = (3, 3)
    session.player.x, session.player.y = (7, 7)
    forbidden = {(1, 1), (2, 1), *(point for point, _ in stage9.glyphs(session.juggernaut, 0))}
    for _ in range(20):
        floor.entities.clear()
        queue = Counter({(0, "h2"): 1})
        game_engine._process_respawn_queue(
            session.floors, session.player, session.floor, queue,
            d.MONSTER_RESPAWN_INTERVAL, stage_num=9, juggernaut=session.juggernaut,
        )
        assert floor.entities
        spawned = floor.entities[-1]
        assert (spawned.x, spawned.y) not in forbidden


def test_juggernaut_breaking_prunes_and_shortens_when_cells_are_cleared():
    floors, _, juggernaut = stage9.build()
    floor = floors[0]
    floor.field[7][5:7] = [d.CHAR_BARRICADE, d.CHAR_WALL]
    juggernaut.position = (5, 8)
    juggernaut.route.clear()
    juggernaut.route.append((5, 7))
    juggernaut.breaking = [(5, 7), (6, 7)]
    juggernaut.next_turn = 100

    # Opening one of the two cells removes it and shortens the remaining wait.
    floor.field[7][5] = d.CHAR_FLOOR
    assert juggernaut.advance(stage9.terrain(floors), 89) == ""
    assert juggernaut.breaking == [(6, 7)]
    assert juggernaut.next_turn == 89 + stage9.BREAK_TURNS

    # Breaking the last wall clears breaking and lets Juggernaut resume on the next turn.
    floor.field[7][6] = d.CHAR_FLOOR
    assert juggernaut.advance(stage9.terrain(floors), 90) == ""
    assert juggernaut.breaking == []
    assert juggernaut.next_turn == 91
    juggernaut.advance(stage9.terrain(floors), 91)
    assert juggernaut.position == (5, 7)


@pytest.mark.parametrize("covered", [False, True])
def test_juggernaut_respawn_chooses_another_cell_on_repeat_or_covered_checkpoint(covered):
    floors, _, juggernaut = stage9.build()
    juggernaut.position = (3, 3)
    floor = floors[0]
    checkpoint = (3, 3) if covered else (2, 2)
    destination = stage9.respawn_destination(floor, 0, juggernaut, checkpoint, repeated=not covered)
    assert destination != checkpoint
    assert destination not in dict(stage9.glyphs(juggernaut, 0))
    assert floor.field[destination[1]][destination[0]] == d.CHAR_FLOOR


def test_juggernaut_prefers_north_then_side_and_breaches_before_backtracking():
    field = [
        [d.CHAR_FLOOR] * stage9.FIELD_WIDTH for _ in range(stage9.SOUTH_ROW + 1)
    ]
    column, row = stage9.tile_at(stage9.START)
    north_wall = row * (d.TILE_HEIGHT + 1)
    side_wall = d.FIELD_X_MARGIN + (column + 1) * (d.TILE_WIDTH + 1)

    juggernaut = stage9.Juggernaut(field)
    assert juggernaut.target_room == (column, row - 1)
    assert juggernaut.route[-1][1] == north_wall - 2

    field[north_wall] = [d.CHAR_WALL] * stage9.FIELD_WIDTH
    for y in range(north_wall + 1, stage9.SOUTH_ROW):
        field[y][side_wall + d.TILE_WIDTH + 1] = d.CHAR_WALL
    juggernaut = stage9.Juggernaut(field)
    assert juggernaut.target_room == (column + 1, row)
    assert juggernaut.route[-1][0] == side_wall + 1

    floor = stage9.FLOOR_COUNT - 1
    top = floor * stage9.FLOOR_STRIDE
    first_leg = tuple((x, y - top) for x, y in juggernaut.route)
    rooms = {(x, y) for x in range(d.TILE_NUM_X) for y in range(d.TILE_NUM_Y)}
    seen = {index: rooms for index in range(stage9.FLOOR_COUNT)}
    forecast = stage9.route_on_floor(juggernaut, floor, field, seen)
    assert forecast[:len(first_leg)] == first_leg
    assert forecast[-1][1] == 0
    unseen_row = d.TILE_NUM_Y - 2
    seen[floor] = rooms - {(column + 1, unseen_row)}
    shortened = stage9.route_on_floor(juggernaut, floor, field, seen)
    assert shortened[:len(first_leg)] == first_leg
    assert shortened[-1][1] == (unseen_row + 1) * (d.TILE_HEIGHT + 1)
    assert juggernaut.position == stage9.START
    assert not juggernaut.breaking
    assert tuple((x, y - top) for x, y in juggernaut.route) == first_leg
    assert field[north_wall][side_wall + 1] == d.CHAR_WALL

    for _ in range(len(juggernaut.route)):
        juggernaut.advance(field, juggernaut.next_turn)
    assert juggernaut.room == (column + 1, row)
    assert juggernaut.target_room == (column + 1, row - 1)

    breaking_message = ""
    for _ in range(len(juggernaut.route)):
        breaking_message = juggernaut.advance(field, juggernaut.next_turn)
        if breaking_message:
            break
    assert breaking_message == i18n.t("-- The Juggernaut is breaking through a wall.")
    assert juggernaut.breaking
    assert all(y == north_wall for _, y in juggernaut.breaking)
    assert juggernaut.advance(field, juggernaut.next_turn) == ""


def test_juggernaut_route_steps_around_a_fragment_when_that_is_quicker():
    field = [[d.CHAR_FLOOR] * 12 for _ in range(12)]
    field[7][5] = d.CHAR_GOLEM_WALL
    columns, rows = range(1, 10), range(0, 11)

    route = stage9._shortest_route(field, (5, 10), {(5, 4)}, columns, rows)

    # Straight up breaks the fragment (a step, a break and an interval);
    # stepping aside one column and back takes two steps and breaks nothing.
    assert route[-1] == (5, 4)
    assert all(
        field[y][x] == d.CHAR_FLOOR for point in route for x, y in stage9._juggernaut_cells(point)
    )
    assert len(route) == 8
    # Without fragments, routes stay the breadth-first ones.
    field[7][5] = d.CHAR_FLOOR
    assert stage9._shortest_route(field, (5, 10), {(5, 4)}, columns, rows) == [
        (5, y) for y in range(9, 3, -1)
    ]


def test_juggernaut_breaks_fragments_of_a_golem_slain_below_an_opening_and_goes_north():
    # As in a played Stage 9: a Golem slain just below a four-cell opening
    # north strews its fragments there. The Juggernaut breaks its way
    # through them and the opening, and breaks no wall.
    field = [
        [d.CHAR_FLOOR] * stage9.FIELD_WIDTH for _ in range(stage9.SOUTH_ROW + 1)
    ]
    column, row = stage9.tile_at(stage9.START)
    north_wall = row * (d.TILE_HEIGHT + 1)
    left = d.FIELD_X_MARGIN + column * (d.TILE_WIDTH + 1)
    opening = range(left + 2, left + 6)
    field[north_wall] = [
        d.CHAR_FLOOR if x in opening else d.CHAR_WALL for x in range(stage9.FIELD_WIDTH)
    ]
    golem_x, golem_y = opening[1], north_wall + 3
    fragments = {(golem_x + dx, golem_y + dy) for dx, dy in d.ROCK_SPREAD_OFFSETS}
    for x, y in fragments:
        field[y][x] = d.CHAR_GOLEM_WALL

    juggernaut = stage9.Juggernaut(field)
    assert juggernaut.target_room == (column, row - 1)
    assert not juggernaut.breaching_north

    broken = set()
    for _ in range(200):
        if juggernaut.room != (column, row):
            break
        juggernaut.advance(field, juggernaut.next_turn)
        broken.update(juggernaut.breaking)
    assert juggernaut.room == (column, row - 1)
    assert broken and broken <= fragments
    assert all(field[north_wall][x] == d.CHAR_WALL
               for x in range(stage9.FIELD_WIDTH) if x not in opening)


def test_juggernaut_routes_through_golem_fragments_and_breaks_them_on_its_way():
    field = [
        [d.CHAR_FLOOR] * stage9.FIELD_WIDTH for _ in range(stage9.SOUTH_ROW + 1)
    ]
    column, row = stage9.tile_at(stage9.START)
    north_wall = row * (d.TILE_HEIGHT + 1)
    juggernaut = stage9.Juggernaut(field)
    open_route = list(juggernaut.route)

    # A row of Golem fragments across the open route north does not turn
    # it aside: it is broken where the route meets it.
    x, y = open_route[len(open_route) // 2]
    field[y] = [d.CHAR_GOLEM_WALL] * stage9.FIELD_WIDTH
    juggernaut = stage9.Juggernaut(field)
    assert list(juggernaut.route) == open_route
    assert juggernaut.target_room == (column, row - 1)
    assert not juggernaut.breaching_north

    message = ""
    for _ in range(len(juggernaut.route) + 1):
        message = juggernaut.advance(field, juggernaut.next_turn)
        if juggernaut.breaking:
            break
    assert message == i18n.t("-- The Juggernaut is breaking through a wall.")
    assert sorted(juggernaut.breaking) == [(x, y), (x + 1, y)]

    juggernaut.advance(field, juggernaut.next_turn)
    assert field[y][x] == field[y][x + 1] == stage9.RUBBLE
    position = juggernaut.position
    juggernaut.advance(field, juggernaut.next_turn)
    assert juggernaut.position != position
    assert list(juggernaut.route) == open_route[open_route.index(juggernaut.position) + 1:]

    # A north wall of fragments is broken through like walls.
    field[north_wall] = [d.CHAR_GOLEM_WALL] * stage9.FIELD_WIDTH
    juggernaut = stage9.Juggernaut(field)
    assert juggernaut.target_room == (column, row - 1)
    for _ in range(len(juggernaut.route) + 1):
        juggernaut.advance(field, juggernaut.next_turn)
        if juggernaut.breaking:
            break
    assert juggernaut.breaking
    assert all(y == north_wall for _, y in juggernaut.breaking)


def test_barricade_look_follows_the_boundary_and_takes_turns():
    row = d.TILE_HEIGHT + 1
    column = d.FIELD_X_MARGIN + d.TILE_WIDTH + 1
    # Sites are every other cell, where x + y is even; along a boundary row
    # the looks take turns.
    looks = [d.barricade_look(x, row) for x in range(4 + row % 2, 14, 2)]
    assert all(look.startswith("ew-") for look in looks)
    assert all(a != b for a, b in zip(looks, looks[1:]))
    # Down a boundary column too, the sites' looks take turns.
    sites = [y for y in range(1, d.TILE_HEIGHT + 1) if (column + y) % 2 == 0]
    looks = [d.barricade_look(column, y) for y in sites]
    assert all(look.startswith("ns-") for look in looks)
    assert all(a != b for a, b in zip(looks, looks[1:]))


def test_mason_toggles_only_checkerboard_sites():
    floors, player, juggernaut = stage9.build()
    floor = floors[player.current_floor]
    y = d.TILE_HEIGHT + 1
    for x in (4, 5, 6, 9, 10, 11):
        floor.field[y][x] = d.CHAR_FLOOR

    construction = stage9.Construction()
    glyphs = dict(construction.glyphs(floor, player.current_floor, show_sites=True))
    assert "".join(glyphs.get((x, y), "_") for x in (4, 5, 6)) == "_._"
    assert "".join(glyphs.get((x, y), "_") for x in (9, 10, 11)) == "._."

    player.x, player.y = (4, y)
    assert construction.advance(floors, player, juggernaut, 0, (4, y - 1)) is None
    assert floor.field[y][4] == d.CHAR_FLOOR

    player.x, player.y = point = (5, y)
    assert construction.advance(floors, player, juggernaut, 0, (4, y))
    assert floor.field[y][5] == d.CHAR_BARRICADE
    assert construction.advance(floors, player, juggernaut, 0, point) is None
    assert floor.field[y][5] == d.CHAR_BARRICADE
    # The barricade's look is kept in the cell's decoration for the sprite GUI.
    assert floor.decor[y][5] == d.DECOR_BARRICADE_PREFIX + d.barricade_look(5, y)
    assert construction.advance(floors, player, juggernaut, 0, (6, y))
    assert floor.field[y][5] == d.CHAR_FLOOR
    assert floor.decor[y][5] == d.DECOR_NONE

    floor.decor[y][5] = d.DECOR_RUBBLE_PREFIX + "a"
    assert construction.advance(floors, player, juggernaut, 0, (4, y))
    assert floor.field[y][5] == d.CHAR_BARRICADE
    assert floor.decor[y][5] == d.DECOR_BARRICADE_PREFIX + d.barricade_look(5, y)


@pytest.mark.parametrize(("enemy", "replacement"), [("X", d.CHAR_CALTROP), ("g", d.CHAR_GOLEM_WALL)])
def test_stage9_hazards_replace_barricade_terrain(enemy, replacement):
    session = GameSession(9)
    floor = session.floors[0]
    floor.field[8][5:7] = [d.CHAR_FLOOR] * 2
    floor.field[7][5] = d.CHAR_BARRICADE
    floor.decor[7][5] = d.DECOR_BARRICADE_PREFIX + d.barricade_look(5, 7)
    floor.entities = [d.Monster(6, 8, d.CHAR_TO_MONSTER_TRIBE[enemy])]
    session.player.x, session.player.y = (5, 8)
    session.player.level = 50

    session.step((1, 0))

    assert floor.field[7][5] == replacement
    # The barricade's look goes with it.
    assert floor.decor[7][5] == d.DECOR_NONE
    assert stage9.terrain(session.floors)[7][5] == replacement
    assert (5, 7) not in dict(session.view()["barricade_glyphs"])


def test_stage9_mason_leaves_a_wall_open_on_the_turn_it_is_broken():
    session = GameSession(9)
    floor = session.floors[0]
    floor.entities.clear()
    floor.field[7][4:6] = [d.CHAR_FLOOR, d.CHAR_WALL]
    session.player.x, session.player.y = (4, 7)
    d.take_monster_item(session.player, d.ITEM_SWORD_X1_5, "c")

    session.step((1, 0))

    assert (session.player.x, session.player.y) == (5, 7)
    assert floor.field[7][5] == d.CHAR_FLOOR
    assert session.player.item_uses == d.SWORD_USES - 1

    session.step((-1, 0))
    session.step((1, 0))
    assert floor.field[7][5] == d.CHAR_BARRICADE


@pytest.mark.parametrize("terrain", [d.CHAR_CALTROP, d.CHAR_GOLEM_WALL])
def test_stage9_mason_leaves_cleared_terrain_open(terrain):
    session = GameSession(9)
    floor = session.floors[0]
    floor.entities.clear()
    floor.field[7][4:6] = [d.CHAR_FLOOR, terrain]
    session.player.x, session.player.y = (4, 7)
    if terrain == d.CHAR_GOLEM_WALL:
        session.player.members.append(d.PartyMember(4, 7, d.MEMBER_ROGUE))

    session.step((1, 0))

    assert (session.player.x, session.player.y) == (5, 7)
    assert floor.field[7][5] == d.CHAR_FLOOR

    session.step((-1, 0))
    session.step((1, 0))
    assert floor.field[7][5] == d.CHAR_BARRICADE


def test_stage9_player_can_open_barricade_with_mason():
    session = GameSession(9)
    floor = session.floors[0]
    floor.entities.clear()
    floor.field[7][4:6] = [d.CHAR_FLOOR, d.CHAR_BARRICADE]
    session.player.x, session.player.y = (4, 7)
    mason = session.player.members.pop()
    assert mason.role == d.MEMBER_MASON

    session.step((1, 0))
    assert (session.player.x, session.player.y) == (4, 7)
    assert floor.field[7][5] == d.CHAR_BARRICADE

    session.player.members.append(mason)
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (5, 7)
    assert floor.field[7][5] == d.CHAR_FLOOR


def test_stage9_juggernaut_breach_leaves_rubble_without_erasing_new_caltrops():
    floors, _, juggernaut = stage9.build()
    construction = stage9.Construction()
    floor = floors[0]
    floor.field[7][5:8] = [d.CHAR_BARRICADE, d.CHAR_CALTROP, d.CHAR_GOLEM_WALL]
    juggernaut.breaking = [(5, 7), (6, 7), (7, 7)]
    breaking = set(juggernaut.breaking)

    juggernaut.advance(stage9.terrain(floors), juggernaut.next_turn)
    construction.finish_breach(floors, breaking)

    # A Golem fragment is broken like the wall it replaced.
    assert floor.field[7][5:8] == [d.CHAR_FLOOR, d.CHAR_CALTROP, d.CHAR_FLOOR]
    assert floor.decor[7][5:8] == [d.DECOR_RUBBLE_PREFIX + d.rubble_look(5, 7), d.DECOR_NONE,
                                   d.DECOR_RUBBLE_PREFIX + d.rubble_look(7, 7)]
    assert dict(construction.glyphs(floor, 0, False)) == {
        (5, 7): stage9.RUBBLE, (7, 7): stage9.RUBBLE}


def test_stage9_breach_through_a_shared_edge_wall_leaves_a_stair_without_rubble():
    floors, _, _ = stage9.build()
    construction = stage9.Construction()
    upper, lower = floors[0], floors[1]
    x = 30
    assert lower.field[0][x] == d.CHAR_WALL
    lower.field[0][x] = stage9.RUBBLE

    construction.finish_breach(floors, {(x, stage9.FLOOR_STRIDE)})

    assert lower.field[0][x] != stage9.RUBBLE
    assert (x, 0) in lower.broken_walls
    assert all(not stage9.is_rubble(value) for floor in (upper, lower)
               for row in floor.decor for value in row)
    assert not construction.glyphs(lower, 1, False)


@pytest.mark.parametrize("language", ["en", "ja"])
def test_stage9_start_message_omits_seed(language):
    i18n.set_language(language)
    rand.set_seed(54321)
    session = GameSession(9, seed_str="v6.10.2-none-9.1-54321")

    ticks, text = d.STAGE_START_MESSAGES[9]
    assert session.message[0] == ticks
    assert session.message[1] == i18n.t(text)
    assert session.message[1].importance == 1
    assert "54321" not in session.message[1]
    assert "Seed" not in session.message[1]


def test_stage9_places_barriers_around_w_and_clears_them_on_defeat():
    rand.set_seed(18761)
    session = GameSession(9)
    floor = session.floors[2]
    wyrms = [e for e in floor.entities if isinstance(e, d.Monster) and e.tribe.char == "w"]
    hurlhorns = [e for e in floor.entities if isinstance(e, d.Monster) and e.tribe.char == "h"]
    assert len(wyrms) == 2

    wyrm_ring = {point for wyrm in wyrms for point in stage56.barrier_cells(floor, wyrm)}
    assert all((h.x, h.y) not in wyrm_ring for h in hurlhorns)

    occupied = {(e.x, e.y) for e in floor.entities}
    reserved = {floor.up, floor.down, *floor.up_stairs, *floor.down_stairs}
    barriers = {
        point
        for wyrm in wyrms
        for point in stage56.barrier_cells(floor, wyrm)
        if floor.field[point[1]][point[0]] == d.CHAR_BARRIER
    }
    assert barriers
    for wyrm in wyrms:
        for x, y in stage56.barrier_cells(floor, wyrm):
            if (x, y) not in occupied and (x, y) not in reserved:
                assert floor.field[y][x] != d.CHAR_FLOOR

    target = wyrms[0]
    other_cells = set(stage56.barrier_cells(floor, wyrms[1]))
    party = stage56.monster_party(floor, target, stage9_parties=True)
    for member in party:
        floor.entities.remove(member)
    for member in party:
        game_engine._defeat_monster(
            member, floor, session.player, [2], [floor.up], Counter(),
            floors=session.floors, stage_num=9,
        )
    remaining = other_cells if wyrms[1] in floor.entities else set()
    for x, y in set(stage56.barrier_cells(floor, target)) - remaining:
        assert floor.field[y][x] != d.CHAR_BARRIER


def test_stage9_room_openings_are_four_cells_wide():
    rand.set_seed(12345)
    floors, _, _ = stage9.build()
    horizontal_widths = []
    vertical_widths = []
    for floor in floors:
        for ty in range(d.TILE_NUM_Y):
            top = ty * (d.TILE_HEIGHT + 1) + 1
            for tx in range(d.TILE_NUM_X - 1):
                x = d.FIELD_X_MARGIN + (tx + 1) * (d.TILE_WIDTH + 1)
                opened = sum(
                    floor.field[y][x] != d.CHAR_WALL
                    for y in range(top, top + d.TILE_HEIGHT)
                )
                if opened:
                    horizontal_widths.append(opened)
        for ty in range(d.TILE_NUM_Y - 1):
            y = (ty + 1) * (d.TILE_HEIGHT + 1)
            for tx in range(d.TILE_NUM_X):
                left = d.FIELD_X_MARGIN + tx * (d.TILE_WIDTH + 1) + 1
                opened = sum(
                    floor.field[y][x] != d.CHAR_WALL
                    for x in range(left, left + d.TILE_WIDTH)
                )
                if opened:
                    vertical_widths.append(opened)
    assert horizontal_widths and set(horizontal_widths) == {4}
    assert vertical_widths and set(vertical_widths) == {4}


@pytest.mark.parametrize("language", ["en", "ja"])
def test_juggernaut_waits_until_start_turn_then_announces_and_moves_every_five_turns(language):
    i18n.set_language(language)
    rand.set_seed(12345)
    session = GameSession(9, seed_str="12345")
    juggernaut = session.juggernaut
    assert juggernaut is not None
    assert juggernaut.next_turn == stage9.START_TURN == 250
    assert stage9.MOVE_INTERVAL == 5

    field = stage9.terrain(session.floors)
    rooms = {(x, y) for x in range(d.TILE_NUM_X) for y in range(d.TILE_NUM_Y)}
    seen = {index: rooms for index in range(stage9.FLOOR_COUNT)}
    assert stage9.route_on_floor(juggernaut, stage9.FLOOR_COUNT - 1, field, seen)
    assert not juggernaut.started

    # Before turn 250, Juggernaut stays put and does not announce movement.
    assert juggernaut.advance(field, stage9.START_TURN - 1) == ""
    assert juggernaut.position == stage9.START
    assert not juggernaut.started

    # On turn 250, GameSession advances Juggernaut and shows the start message.
    floor0 = session.floors[0]
    floor0.entities.clear()
    floor0.field[3][6:8] = [d.CHAR_FLOOR, d.CHAR_FLOOR]
    session.player.x, session.player.y = (6, 3)
    for member in session.player.members:
        member.x, member.y = (6, 3)
    session.turn = stage9.START_TURN - 1

    session.step((1, 0))

    assert session.turn == stage9.START_TURN
    assert juggernaut.position != stage9.START
    assert juggernaut.started
    assert juggernaut.next_turn == stage9.START_TURN + stage9.MOVE_INTERVAL
    assert session.message[1] == i18n.t("-- The Juggernaut has started moving!")
    assert session.message[1].importance == 7

    # The next normal step occurs 5 turns later without repeating the start message.
    pos_after_first = juggernaut.position
    field = stage9.terrain(session.floors)
    assert juggernaut.advance(field, stage9.START_TURN + stage9.MOVE_INTERVAL - 1) == ""
    assert juggernaut.position == pos_after_first
    next_event = juggernaut.advance(field, stage9.START_TURN + stage9.MOVE_INTERVAL)
    assert juggernaut.position != pos_after_first
    assert next_event != i18n.t("-- The Juggernaut has started moving!")


def test_stage9_knights_start_one_per_floor_and_spawn_four_more_on_random_floors():
    def floor_knights(floor):
        return [
            entity for entity in floor.entities
            if isinstance(entity, d.PartyMember) and entity.role == d.MEMBER_KNIGHT
        ]

    rand.set_seed(12345)
    floors, player, juggernaut = stage9.build()
    initial_counts = [len(floor_knights(floor)) for floor in floors]
    assert initial_counts == [1, 1, 1, 1]
    assert sum(initial_counts) == d.STAGE9_INITIAL_KNIGHTS == 4
    assert d.STAGE9_TOTAL_KNIGHTS == 8

    bx, by = floors[0].bridgehead or stage9.START_PLAYER
    first_floor_knight = floor_knights(floors[0])[0]
    assert abs(first_floor_knight.x - bx) + abs(first_floor_knight.y - by) >= d.STAGE9_KNIGHT_BASE_DISTANCE

    last_spawn = (d.STAGE9_TOTAL_KNIGHTS - d.STAGE9_INITIAL_KNIGHTS) * d.STAGE9_KNIGHT_SPAWN_INTERVAL
    assert d.STAGE9_KNIGHT_SPAWN_INTERVAL == 50 and last_spawn == 200
    for turn in range(1, last_spawn + d.STAGE9_KNIGHT_SPAWN_INTERVAL + 1):
        stage9.spawn_knight(floors, player, juggernaut, turn)
        expected = min(
            d.STAGE9_TOTAL_KNIGHTS,
            d.STAGE9_INITIAL_KNIGHTS + turn // d.STAGE9_KNIGHT_SPAWN_INTERVAL,
        )
        assert sum(len(floor_knights(floor)) for floor in floors) == expected

    assert sum(len(floor_knights(floor)) for floor in floors) == 8
    for knight in floor_knights(floors[0]):
        assert abs(knight.x - bx) + abs(knight.y - by) >= d.STAGE9_KNIGHT_BASE_DISTANCE

    # Across multiple seeds, timed spawns land on all four floors.
    spawned_floors = set()
    for seed in range(20):
        rand.set_seed(seed)
        f_list, p, j = stage9.build()
        before = [len(floor_knights(floor)) for floor in f_list]
        for turn in range(d.STAGE9_KNIGHT_SPAWN_INTERVAL, last_spawn + 1, d.STAGE9_KNIGHT_SPAWN_INTERVAL):
            stage9.spawn_knight(f_list, p, j, turn)
        after = [len(floor_knights(floor)) for floor in f_list]
        for index, (b_count, a_count) in enumerate(zip(before, after, strict=True)):
            if a_count > b_count:
                spawned_floors.add(index)
    assert spawned_floors == {0, 1, 2, 3}


def test_bridgehead_terrain_blocks_hazards_monsters_and_allows_player_routing():
    from arlq.pathfinding import find_path

    rand.set_seed(12345)
    session = GameSession(9, seed_str="12345")
    floor = session.floors[0]
    bx, by = floor.bridgehead
    bridgehead_cells = ((bx, by), (bx + 1, by))
    assert all(floor.field[y][x] == d.CHAR_BRIDGEHEAD for x, y in bridgehead_cells)

    # Player can pathfind and walk onto the bridgehead normally.
    seen = [[1] * len(row) for row in floor.field]
    start = (bx, by + 1)
    floor.field[start[1]][start[0]] = d.CHAR_FLOOR
    route = find_path(floor.field, seen, start, (bx, by))
    assert route == [start, (bx, by)]
    reachable = game_engine.reachable_known_cells(
        floor.field, seen, seen, [], session.player,
    )
    assert (bx, by) in reachable

    # Hazards (caltrops, golem walls, monster barriers) and Vortex cannot overwrite or occupy it.
    floor.entities.clear()
    for y in range(max(1, by - 1), min(stage9.FLOOR_STRIDE, by + 3)):
        for x in range(max(1, bx - 2), min(d.FIELD_WIDTH - 1, bx + 4)):
            if (x, y) not in bridgehead_cells:
                floor.field[y][x] = d.CHAR_FLOOR
    session.player.level = 500
    for enemy_char, empowered in (("X", 1), ("g", 1), ("V", 2)):
        floor.entities = [
            d.Monster(bx, by + 1, d.CHAR_TO_MONSTER_TRIBE[enemy_char], empowered=empowered),
            d.Monster(bx + 2, by + 1, d.CHAR_TO_MONSTER_TRIBE["a"]),
        ]
        session.player.x, session.player.y = (bx - 1, by + 1)
        session.step((1, 0))
        assert all(floor.field[y][x] == d.CHAR_BRIDGEHEAD for x, y in bridgehead_cells)
        assert all((e.x, e.y) not in bridgehead_cells for e in floor.entities)

    floor.entities = [d.Monster(bx, by + 1, d.CHAR_TO_MONSTER_TRIBE["w"])]
    stage56.initialize_monster_barriers(floor)
    assert all(floor.field[y][x] == d.CHAR_BRIDGEHEAD for x, y in bridgehead_cells)


@pytest.mark.parametrize("partial", [False, True])
def test_juggernaut_breaks_bridgehead_into_rubble_and_disables_recovery(partial):
    rand.set_seed(12345)
    session = GameSession(9, seed_str="12345")
    floors = session.floors
    floor = floors[0]
    juggernaut = session.juggernaut
    construction = session.construction
    assert juggernaut is not None and construction is not None
    bx, by = floor.bridgehead
    bridgehead_cells = ((bx, by), (bx + 1, by))
    assert all(floor.field[y][x] == d.CHAR_BRIDGEHEAD for x, y in bridgehead_cells)

    # Seal the 1F room's sides so the Juggernaut breaches north through the bridgehead.
    column, row = stage9.tile_at((bx, by))
    width, height = d.TILE_WIDTH + 1, d.TILE_HEIGHT + 1
    left = d.FIELD_X_MARGIN + column * width
    top = row * height
    start_x = bx if not partial else (bx + 1 if bx + 2 < left + width else bx - 1)
    breach = set(stage9._juggernaut_cells((start_x, by)))
    for y in range(top + 1, top + height):
        floor.field[y][left] = d.CHAR_WALL
        floor.field[y][left + width] = d.CHAR_WALL
        for x in range(left + 1, left + width):
            if (x, y) not in bridgehead_cells:
                # The bridgehead's row is walled but where the body breaches,
                # so no breach can go around it.
                floor.field[y][x] = (d.CHAR_WALL if y == by and (x, y) not in breach
                                     else d.CHAR_FLOOR)

    juggernaut.position = (start_x, by + 1)
    juggernaut.room = (column, row)
    juggernaut.previous_room = None
    juggernaut.breaking.clear()
    juggernaut._plan(stage9.terrain(floors))

    # First advance starts breaking the bridgehead cell(s).
    turn = juggernaut.next_turn
    juggernaut.advance(stage9.terrain(floors), turn)
    expected_hits = [cell for cell in stage9._juggernaut_cells((start_x, by)) if cell in bridgehead_cells]
    assert len(expected_hits) == (1 if partial else 2)
    assert set(juggernaut.breaking) == set(expected_hits)
    assert juggernaut.next_turn == turn + stage9.BREAK_TURNS * len(expected_hits)

    # Completing the breach destroys the whole bridgehead and leaves rubble.
    breaking = set(juggernaut.breaking)
    juggernaut.advance(stage9.terrain(floors), juggernaut.next_turn)
    assert not juggernaut.breaking
    construction.finish_breach(floors, breaking)

    assert floor.bridgehead is None
    assert all(floor.field[y][x] == d.CHAR_FLOOR for x, y in bridgehead_cells)
    assert [floor.decor[y][x] for x, y in bridgehead_cells] == [
        d.DECOR_BRIDGEHEAD_RUINS_PREFIX + "/", d.DECOR_BRIDGEHEAD_RUINS_PREFIX + "\\"]
    glyphs = dict(construction.glyphs(floor, 0, False))
    assert all(glyphs.get(cell) == stage9.RUBBLE for cell in bridgehead_cells)
    assert all(not game_engine.bridgehead.in_bridgehead(floor, cell) for cell in bridgehead_cells)

    # Move the Juggernaut away and verify neither rubble cell recovers LP or refills Iris.
    juggernaut.position = stage9.START
    juggernaut.next_turn = 1000
    floor.entities.clear()
    player = session.player
    iris = player.iris
    assert iris is not None
    for target_x, target_y in bridgehead_cells:
        player.x, player.y = (target_x, target_y + 1)
        player.lp = 15
        iris.rations = 0
        session.step((0, -1))
        assert (player.x, player.y) == (target_x, target_y)
        assert player.lp == 15 - d.movement_lp_cost(player)
        assert iris.rations == 0

    # Iris returning from a lower floor still works after the bridgehead is gone.
    player.members.remove(iris)
    floors[1].entities.append(iris)
    stage7.return_waiting_iris(floors, player, 0)
    assert iris in floor.entities and iris not in floors[1].entities


def test_stage9_party_is_drawn_as_iris_one_knight_and_the_mason():
    from arlq import display
    player = d.Player(10, 5, 100, 90)
    player.members.extend([
        d.PartyMember(9, 5, d.MEMBER_IRIS_V3), d.PartyMember(8, 5, d.MEMBER_MASON),
        d.PartyMember(7, 5, d.MEMBER_KNIGHT), d.PartyMember(7, 5, d.MEMBER_KNIGHT),
        d.PartyMember(6, 5, d.MEMBER_KNIGHT),
    ])
    glyphs = display.stage9_party_members(player)
    assert [(g.x, g.y, g.member_role) for g in glyphs] == [
        (9, 5, d.MEMBER_IRIS_V3), (8, 5, d.MEMBER_KNIGHT), (7, 5, d.MEMBER_MASON)]
    assert display.stage9_knights(player) == 3
    assert f"K: 3/{d.STAGE9_TOTAL_KNIGHTS}  " in display.status_prefix(player, 9, 0)
    assert "K: 3/" not in display.status_prefix(player, 7, 0)


@pytest.mark.parametrize("with_iris", [True, False])
def test_stage9_knight_joining_is_reported_where_it_lay(with_iris):
    session = GameSession(9)
    floor = session.floors[0]
    floor.entities = [d.PartyMember(6, 7, d.MEMBER_KNIGHT)]
    floor.field[7][4:7] = [d.CHAR_FLOOR] * 3
    player = session.player
    player.x, player.y = (5, 7)
    if not with_iris:
        player.members = [m for m in player.members if m.role != d.MEMBER_IRIS_V3]

    result = session.step((1, 0))

    joins = [event for event in result.events if isinstance(event, MemberJoined)]
    if with_iris:
        assert joins == [MemberJoined(0, (6, 7), d.MEMBER_KNIGHT)]
    else:
        # Without Iris.v3's potion the Knight stays where it lies.
        assert joins == []


@pytest.mark.parametrize("stage_num, tone", [(9, "red"), (4, "blue")])
def test_stage9_party_is_colored_by_its_total_strength(stage_num, tone):
    from arlq import display
    bison = d.CHAR_TO_MONSTER_TRIBE["b"]
    party = [d.Monster(5, 5, bison), d.Monster(5, 6, bison)]
    # Another species beside them is not in their Stage 9 party.
    amoeba = d.Monster(6, 5, d.CHAR_TO_MONSTER_TRIBE["a"])
    entities = [*party, amoeba]
    known = {d.monster_type_key(entity) for entity in entities}
    attack = d.monster_level(party[0])
    assert d.monster_level(party[1]) <= attack < sum(map(d.monster_level, party))

    tones = display.stage_party_tones(entities, known, attack, stage_num)

    if stage_num == 9:
        assert [tones[monster] for monster in party] == [tone, tone]
        assert tones[amoeba] == ("blue" if d.monster_level(amoeba) <= attack else "red")
    else:
        # Monsters fight alone there.
        assert tones is None



def test_stage9_lone_monster_is_fought_by_the_party_as_on_stages_5_to_7():
    session = GameSession(9)
    player = session.player
    floor = session.floors[0]
    x, y = player.x + 1, player.y
    floor.field[y][x] = d.CHAR_FLOOR
    floor.entities[:] = [d.Monster(x, y, d.CHAR_TO_MONSTER_TRIBE["b"])]
    session.juggernaut.position = (1, stage9.SOUTH_ROW - 2)
    player.level = 1

    session.step((1, 0))

    assert session.message[1] == i18n.t("-- Your party lost and respawned together.")
