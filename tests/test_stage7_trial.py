from collections import deque

from arlq import defs as d
from arlq.game_session import GameSession

_PASSABLE = (d.CHAR_FLOOR, d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN)


def _stand_above_south_wall(session):
    upper = session.floors[0]
    wall_y = len(upper.field) - 1
    x = next(x for x in range(len(upper.field[0]))
             if upper.field[wall_y - 1][x] == d.CHAR_FLOOR
             and upper.field[wall_y][x] == d.CHAR_WALL
             and session.floors[1].field[1][x] == d.CHAR_FLOOR)
    session.player.x, session.player.y = x, wall_y - 1
    return x, wall_y


def test_stage7_shared_edge_rows_match_and_pair_stairs():
    session = GameSession(7)
    floors = session.floors
    assert len(floors) == d.STAGE7_FLOORS
    assert not floors[0].up_stairs and not floors[-1].down_stairs
    for upper, lower in zip(floors, floors[1:]):
        wall_y = len(upper.field) - 1
        assert upper.down_stairs
        assert [x for x, _ in upper.down_stairs] == [x for x, _ in lower.up_stairs]
        for x, cell in enumerate(upper.field[wall_y]):
            assert (cell == d.CHAR_STAIRS_DOWN) == (lower.field[0][x] == d.CHAR_STAIRS_UP)
            assert cell in (d.CHAR_WALL, d.CHAR_STAIRS_DOWN)
        for x, _ in upper.down_stairs:
            assert upper.field[wall_y - 1][x] == d.CHAR_FLOOR
            assert lower.field[1][x] == d.CHAR_FLOOR


def test_stage7_maze_connects_every_open_cell_across_floors():
    for _ in range(10):
        session = GameSession(7)
        floors = session.floors
        height = len(floors[0].field)
        start = (0, session.player.x, session.player.y)
        seen = {start}
        pending = deque([start])
        while pending:
            f, x, y = pending.popleft()
            nexts = [(f, x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            if floors[f].field[y][x] == d.CHAR_STAIRS_DOWN:
                nexts.append((f + 1, x, 0))
            if y == 0 and floors[f].field[y][x] == d.CHAR_STAIRS_UP:
                nexts.append((f - 1, x, height - 1))
            for nf, nx, ny in nexts:
                if (0 <= ny < height and floors[nf].field[ny][nx] in _PASSABLE
                        and (nf, nx, ny) not in seen):
                    seen.add((nf, nx, ny))
                    pending.append((nf, nx, ny))
        total = sum(cell in _PASSABLE for f in floors for row in f.field for cell in row)
        assert len(seen) == total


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
