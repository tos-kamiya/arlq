from arlq import defs as d
from arlq import stage8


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
    forecast = stage8.route_on_floor(calamity, floor, field)
    assert forecast[:len(first_leg)] == first_leg
    assert forecast[-1][1] == 0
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
