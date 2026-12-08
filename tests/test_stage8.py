from arlq import defs as d
from arlq import stage8, stage56
from arlq.game_session import GameSession


def test_calamity_route_shows_only_rooms_seen_on_the_displayed_floor():
    session = GameSession(8, seed_str="12345")
    # Terrain knowledge can be granted independently of player visibility.
    for floor in session.floors:
        for row in floor.seen:
            row[:] = [1] * len(row)
    assert not session.view(4)["calamity_route"]

    field = session.construction.terrain(session.floors)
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
        for monster in monsters:
            party = stage56.monster_party(floor, monster)
            if monster.tribe.char in ("b", "d") or (index == 0 and monster.tribe.char == "a"):
                assert party == [monster]
            else:
                assert 2 <= len(party) <= 3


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
    assert "".join(glyphs.get((x, y), "_") for x in (4, 5, 6)) == "_+_"
    assert "".join(glyphs.get((x, y), "_") for x in (9, 10, 11)) == "+_+"

    player.x, player.y = (4, y)
    assert construction.advance(floors, player, calamity, 0, (4, y - 1)) is None
    assert not construction.walls

    player.x, player.y = point = (5, y)
    assert construction.advance(floors, player, calamity, 0, (4, y))
    assert construction.walls == {point}
    assert construction.advance(floors, player, calamity, 0, point) is None
    assert construction.walls == {point}
    assert construction.advance(floors, player, calamity, 0, (6, y))
    assert not construction.walls

    construction.rubble.add(point)
    assert construction.advance(floors, player, calamity, 0, (4, y))
    assert construction.walls == {point}
    assert not construction.rubble
