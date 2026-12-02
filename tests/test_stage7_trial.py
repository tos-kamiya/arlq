from arlq import defs as d
from arlq.game_session import GameSession


def test_stage7_floors_link_south_wall_to_north_stairs():
    session = GameSession(7)
    floors = session.floors
    assert len(floors) == d.STAGE7_FLOORS
    assert not floors[0].up_stairs
    assert not floors[-1].down_stairs
    for upper, lower in zip(floors, floors[1:]):
        wall_y = len(upper.field) - 1
        assert [x for x, _ in upper.down_stairs] == [x for x, _ in lower.up_stairs]
        for (x, y), (lx, ly) in zip(upper.down_stairs, lower.up_stairs):
            assert y == wall_y and upper.field[y][x] == d.CHAR_WALL
            assert upper.field[y - 1][x] == d.CHAR_FLOOR
            assert ly == 0 and lower.field[0][lx] == d.CHAR_STAIRS_UP
            assert lower.field[1][lx] == d.CHAR_FLOOR


def test_stage7_walk_into_south_wall_descends_and_stairs_ascend():
    session = GameSession(7)
    x, wall_y = session.floors[0].down_stairs[0]
    session.player.x, session.player.y = x, wall_y - 1

    session.step((0, 1))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)

    session.step((0, 1))
    assert (session.player.x, session.player.y) == (x, 1)

    session.step((0, -1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, wall_y - 1)
