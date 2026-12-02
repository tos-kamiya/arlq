from arlq import defs as d
from arlq.game_session import GameSession


def _stand_above_south_wall(session):
    upper = session.floors[0]
    wall_y = len(upper.field) - 1
    x = next(x for x in range(len(upper.field[0]))
             if upper.field[wall_y - 1][x] == d.CHAR_FLOOR
             and session.floors[1].field[1][x] == d.CHAR_FLOOR)
    session.player.x, session.player.y = x, wall_y - 1
    return x, wall_y


def test_stage7_shared_edge_rows_start_as_walls():
    session = GameSession(7)
    floors = session.floors
    assert len(floors) == d.STAGE7_FLOORS
    for upper, lower in zip(floors, floors[1:]):
        assert set(upper.field[-1]) == {d.CHAR_WALL}
        assert set(lower.field[0]) == {d.CHAR_WALL}
        assert not upper.down_stairs and not lower.up_stairs


def test_stage7_south_wall_blocks_without_sword():
    session = GameSession(7)
    d.clear_player_item(session.player)
    x, wall_y = _stand_above_south_wall(session)
    session.step((0, 1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, wall_y - 1)


def test_stage7_sword_opens_shared_stair_and_moves_between_edges():
    session = GameSession(7)
    upper, lower = session.floors[0], session.floors[1]
    uses = session.player.item_uses
    x, wall_y = _stand_above_south_wall(session)

    session.step((0, 1))
    assert session.player.item_uses == uses - 1
    assert upper.field[wall_y][x] == d.CHAR_STAIRS_DOWN
    assert lower.field[0][x] == d.CHAR_STAIRS_UP
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)

    session.step((0, 1))
    assert (session.player.x, session.player.y) == (x, 1)

    session.step((0, -1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, wall_y)

    session.step((0, -1))
    session.step((0, 1))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)
    assert session.player.item_uses == uses - 1


def test_stage7_breaking_north_edge_from_below_opens_the_same_stair():
    session = GameSession(7)
    upper, lower = session.floors[0], session.floors[1]
    x, wall_y = _stand_above_south_wall(session)
    session.floor[0] = 1
    session.player.current_floor = 1
    session.player.x, session.player.y = x, 1

    session.step((0, -1))
    assert lower.field[0][x] == d.CHAR_STAIRS_UP
    assert upper.field[wall_y][x] == d.CHAR_STAIRS_DOWN
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, wall_y)
