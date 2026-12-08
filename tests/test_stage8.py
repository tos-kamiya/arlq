from collections import Counter

import pytest

from arlq import defs as d
from arlq import game_engine, stage7, stage8, stage56
from arlq.game_events import Combat, Hurled
from arlq.game_session import GameSession
from arlq.stage_types import Floor
from arlq.trace import TraceRecorder


def test_calamity_route_shows_only_rooms_seen_on_the_displayed_floor():
    session = GameSession(8, seed_str="12345")
    # Terrain knowledge can be granted independently of player visibility.
    for floor in session.floors:
        for row in floor.seen:
            row[:] = [1] * len(row)
    assert not session.view(4)["calamity_route"]

    field = stage8.terrain(session.floors)
    rooms = {(x, y) for x in range(d.TILE_NUM_X) for y in range(d.TILE_NUM_Y)}
    all_seen = {index: rooms.copy() for index in range(len(session.floors))}
    forecast = stage8.route_on_floor(session.calamity, 2, field, all_seen)
    x, y = next(point for point in forecast if not stage8._room_boundary(point))
    session.floor[0] = session.player.current_floor = 2
    session.player.x, session.player.y = x, y
    assert not session.view(2)["calamity_route"]
    assert stage8.tile_at((x, y)) in session.calamity_seen_rooms[2]

    session.floor[0] = session.player.current_floor = 0
    session.player.x, session.player.y = stage8.START_PLAYER
    session.calamity_seen_rooms.update({3: all_seen[3], 4: all_seen[4]})
    assert (x, y) in session.view(2)["calamity_route"]
    session.calamity_seen_rooms[3].clear()
    assert not session.view(2)["calamity_route"]
    assert session.view(4)["calamity_route"]


def test_stage8_has_five_floors_and_lp_suppliers_spawn_alone():
    floors, _, calamity = stage8.build()
    assert len(floors) == 5
    assert stage8.floor_index(calamity.position) == 4
    assert len(floors[-1].up_stairs) == 4

    for index, floor in enumerate(floors):
        monsters = [entity for entity in floor.entities if isinstance(entity, d.Monster)]
        assert monsters
        assert [monster.empowered for monster in monsters if monster.tribe.char == "w"] == (
            [1, 1] if index == 3 else []
        )
        assert [monster.empowered for monster in monsters if monster.tribe.char == "h"] == [2, 2]
        for char, count in (("b", (7, 6, 6, 6, 6)[index]), ("d", (7, 6, 7, 7, 5)[index])):
            assert [monster.empowered for monster in monsters if monster.tribe.char == char] == [1] * count
        for monster in monsters:
            party = stage56.monster_party(floor, monster, stage8_parties=True)
            if monster.tribe.char in ("b", "d", "h", "V") or (index == 0 and monster.tribe.char == "a"):
                assert party == [monster]
            else:
                assert len(party) <= 3
                assert all(member.tribe.char == monster.tribe.char for member in party)


@pytest.mark.parametrize(("char", "horizontal_step"), [("a", 0), ("k", 1)])
def test_stage8_respawn_can_join_same_species_of_another_rank(monkeypatch, char, horizontal_step):
    session = GameSession(8)
    existing = d.Monster(3, 3, d.CHAR_TO_MONSTER_TRIBE[char], 1)
    floor = Floor(
        field=[[d.CHAR_FLOOR] * 7 for _ in range(7)],
        entities=[existing], seen=[[0] * 7 for _ in range(7)],
        up=(0, 0), down=(0, 0), island=None,
    )
    session.floors[1] = floor
    monkeypatch.setattr(d, "STAGE8_PARTY_JOIN_PERCENT", 100)
    queue = Counter({(1, f"{char}2"): 1})

    game_engine._process_respawn_queue(
        session.floors, session.player, session.floor, queue,
        d.MARKSMAN_RESPAWN_INTERVAL, stage_num=8,
    )

    assert queue[(1, f"{char}2")] == 0
    spawned = floor.entities[-1]
    assert (abs(spawned.x - existing.x), abs(spawned.y - existing.y)) == (horizontal_step, 1)
    party = stage56.monster_party(floor, existing, stage8_parties=True)
    assert sorted(monster.empowered for monster in party) == [1, 2]


def test_stage8_scattered_monsters_have_distinct_lower_floors():
    floors, _, _ = stage8.build()
    placements = [
        (entity.tribe.char, entity.empowered, index)
        for index, floor in enumerate(floors)
        for entity in floor.entities
        if isinstance(entity, d.Monster) and entity.tribe.char in ("e", "m", "V")
    ]
    assert sorted((char, rank) for char, rank, _ in placements) == [("V", 2), ("e", 1), ("m", 1)]
    assert len({index for _, _, index in placements}) == 3
    assert all(index >= 1 for _, _, index in placements)


def test_stage8_hurlhorn_uses_shared_throw():
    session = GameSession(8)
    floor = session.floors[0]
    floor.field[6][4:8] = [d.CHAR_FLOOR] * 3 + [d.CHAR_WALL]
    floor.entities = [d.Monster(5, 6, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)]
    session.player.x, session.player.y = (4, 6)
    lp = session.player.lp

    result = session.step((1, 0))

    assert any(isinstance(event, Hurled) for event in result.events)
    assert (session.player.x, session.player.y) == (6, 6)
    assert session.player.lp == lp - d.HURLHORN_LP_DAMAGE - 1


def test_hurlhorn_placement_prefers_the_stage_axis():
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
    queue = Counter({(0, "h2"): 1})
    game_engine._process_respawn_queue(
        [floor], player, [0], queue, d.MONSTER_RESPAWN_INTERVAL, stage_num=8,
    )
    assert floor.entities[0].y == 2 and floor.entities[0].x != 25


def test_stage8_iris_returns_to_bridgehead_after_vortex_and_can_refill():
    session = GameSession(8)
    home = session.floors[0]
    player = session.player
    iris = player.iris
    assert iris is not None
    (vortex_floor, vortex), = [
        (index, entity)
        for index, floor in enumerate(session.floors)
        for entity in floor.entities
        if isinstance(entity, d.Monster) and entity.tribe.char == "V"
    ]
    lower = session.floors[vortex_floor]
    assert vortex.empowered == 2
    lower.entities = [vortex]
    lower.field[vortex.y][vortex.x - 1] = d.CHAR_FLOOR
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
    assert stage8.tile_at((iris.x, iris.y)) == stage8.tile_at(home.bridgehead)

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
    assert iris.rations == d.STAGE8_IRIS_RATIONS
    assert player.lp == d.BRIDGEHEAD_RECOVERY_LP


@pytest.mark.parametrize("calamity_moves", [False, True])
@pytest.mark.parametrize("wins", [False, True])
def test_calamity_contact_uses_attack_with_overlapping_monsters(calamity_moves, wins):
    trace = TraceRecorder({"stage": 8})
    session = GameSession(8, trace=trace)
    calamity = session.calamity
    floor = session.floors[0]
    x, y = session.player.x + 1, session.player.y
    monsters = [
        d.Monster(x + 1, y, d.CHAR_TO_MONSTER_TRIBE["a"], 2),
        d.Monster(x, y + 1, d.CHAR_TO_MONSTER_TRIBE["b"]),
    ]
    floor.entities[:] = [*monsters, d.Monster(x + 2, y + 1, d.CHAR_TO_MONSTER_TRIBE["w"])]
    for row in floor.field[y:y + 2]:
        row[x:x + 3] = [d.CHAR_FLOOR] * 3
    calamity.position = (x + int(calamity_moves), y)
    if calamity_moves:
        calamity.route.clear()
        calamity.route.append((x, y))
        calamity.next_turn = 1
    expected = 400 + sum(d.monster_level(monster) for monster in monsters)
    session.player.level = expected if wins else expected - 1
    assert d.current_player_attack(session.player) == session.player.level

    result = session.step((1, 0))

    if wins:
        assert session.phase == "game_over"
        assert session.outcome == trace.outcome == "win"
        assert session.player.stage_won
        assert not session.player.treasure_collected
        assert not any(isinstance(entity, d.Treasure) for entity in floor.entities)
        assert not session.view().get("calamity_glyphs")
        assert result.stop_repeat
        assert any(isinstance(event, Combat) and event.won and event.boss_at == (x, y)
                   for event in result.events)
        assert trace.turns[-1]["world"][-1] == {"type": "calamity_defeated", "attack": expected}
    else:
        assert session.phase == "playing"
        assert str(expected) in result.message[1]


def test_calamity_prefers_north_then_side_and_breaches_before_backtracking():
    field = [
        [d.CHAR_FLOOR] * stage8.FIELD_WIDTH for _ in range(stage8.SOUTH_ROW + 1)
    ]
    column, row = stage8.tile_at(stage8.START)
    north_wall = row * (d.TILE_HEIGHT + 1)
    side_wall = d.FIELD_X_MARGIN + (column + 1) * (d.TILE_WIDTH + 1)

    calamity = stage8.Calamity(field)
    assert calamity.target_room == (column, row - 1)
    assert calamity.route[-1][1] == north_wall - 2

    field[north_wall] = [d.CHAR_WALL] * stage8.FIELD_WIDTH
    for y in range(north_wall + 1, stage8.SOUTH_ROW):
        field[y][side_wall + d.TILE_WIDTH + 1] = d.CHAR_WALL
    calamity = stage8.Calamity(field)
    assert calamity.target_room == (column + 1, row)
    assert calamity.route[-1][0] == side_wall + 1

    floor = stage8.FLOOR_COUNT - 1
    top = floor * stage8.FLOOR_STRIDE
    first_leg = tuple((x, y - top) for x, y in calamity.route)
    rooms = {(x, y) for x in range(d.TILE_NUM_X) for y in range(d.TILE_NUM_Y)}
    seen = {index: rooms for index in range(stage8.FLOOR_COUNT)}
    forecast = stage8.route_on_floor(calamity, floor, field, seen)
    assert forecast[:len(first_leg)] == first_leg
    assert forecast[-1][1] == 0
    unseen_row = d.TILE_NUM_Y - 2
    seen[floor] = rooms - {(column + 1, unseen_row)}
    shortened = stage8.route_on_floor(calamity, floor, field, seen)
    assert shortened[:len(first_leg)] == first_leg
    assert shortened[-1][1] == (unseen_row + 1) * (d.TILE_HEIGHT + 1)
    assert calamity.position == stage8.START
    assert not calamity.breaking
    assert tuple((x, y - top) for x, y in calamity.route) == first_leg
    assert field[north_wall][side_wall + 1] == d.CHAR_WALL

    for _ in range(len(calamity.route)):
        calamity.advance(field, calamity.next_turn)
    assert calamity.room == (column + 1, row)
    assert calamity.target_room == (column + 1, row - 1)

    for _ in range(len(calamity.route)):
        if calamity.advance(field, calamity.next_turn).startswith("Breaking"):
            break
    assert calamity.breaking
    assert all(y == north_wall for _, y in calamity.breaking)


def test_plasterer_toggles_only_checkerboard_sites():
    floors, player, calamity = stage8.build()
    floor = floors[player.current_floor]
    y = d.TILE_HEIGHT + 1
    for x in (4, 5, 6, 9, 10, 11):
        floor.field[y][x] = d.CHAR_FLOOR

    construction = stage8.Construction()
    glyphs = dict(construction.glyphs(floor, player.current_floor, show_sites=True))
    assert "".join(glyphs.get((x, y), "_") for x in (4, 5, 6)) == "_._"
    assert "".join(glyphs.get((x, y), "_") for x in (9, 10, 11)) == "._."

    player.x, player.y = (4, y)
    assert construction.advance(floors, player, calamity, 0, (4, y - 1)) is None
    assert floor.field[y][4] == d.CHAR_FLOOR

    player.x, player.y = point = (5, y)
    assert construction.advance(floors, player, calamity, 0, (4, y))
    assert floor.field[y][5] == d.CHAR_BARRICADE
    assert construction.advance(floors, player, calamity, 0, point) is None
    assert floor.field[y][5] == d.CHAR_BARRICADE
    assert construction.advance(floors, player, calamity, 0, (6, y))
    assert floor.field[y][5] == d.CHAR_FLOOR

    construction.rubble.add(point)
    assert construction.advance(floors, player, calamity, 0, (4, y))
    assert floor.field[y][5] == d.CHAR_BARRICADE
    assert not construction.rubble


@pytest.mark.parametrize(("enemy", "replacement"), [("X", d.CHAR_CALTROP), ("g", d.CHAR_GOLEM_WALL)])
def test_stage8_hazards_replace_barricade_terrain(enemy, replacement):
    session = GameSession(8)
    floor = session.floors[0]
    floor.field[8][5:7] = [d.CHAR_FLOOR] * 2
    floor.field[7][5] = d.CHAR_BARRICADE
    floor.entities = [d.Monster(6, 8, d.CHAR_TO_MONSTER_TRIBE[enemy])]
    session.player.x, session.player.y = (5, 8)
    session.player.level = 50

    session.step((1, 0))

    assert floor.field[7][5] == replacement
    assert stage8.terrain(session.floors)[7][5] == replacement
    assert (5, 7) not in dict(session.view()["barricade_glyphs"])


def test_stage8_player_can_open_barricade_with_plasterer():
    session = GameSession(8)
    floor = session.floors[0]
    floor.entities.clear()
    floor.field[7][4:6] = [d.CHAR_FLOOR, d.CHAR_BARRICADE]
    session.player.x, session.player.y = (4, 7)
    plasterer = session.player.members.pop()
    assert plasterer.role == d.MEMBER_PLASTERER

    session.step((1, 0))
    assert (session.player.x, session.player.y) == (4, 7)
    assert floor.field[7][5] == d.CHAR_BARRICADE

    session.player.members.append(plasterer)
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (5, 7)
    assert floor.field[7][5] == d.CHAR_FLOOR


def test_stage8_calamity_breach_leaves_rubble_without_erasing_new_hazards():
    floors, _, calamity = stage8.build()
    construction = stage8.Construction()
    floor = floors[0]
    floor.field[7][5:8] = [d.CHAR_BARRICADE, d.CHAR_CALTROP, d.CHAR_GOLEM_WALL]
    calamity.breaking = [(5, 7), (6, 7), (7, 7)]
    breaking = set(calamity.breaking)

    calamity.advance(stage8.terrain(floors), calamity.next_turn)
    construction.finish_breach(floors, breaking)

    assert floor.field[7][5:8] == [d.CHAR_FLOOR, d.CHAR_CALTROP, d.CHAR_GOLEM_WALL]
    assert construction.rubble == {(5, 7)}
