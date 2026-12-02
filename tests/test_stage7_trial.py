from collections import Counter, deque

from arlq import defs as d
from arlq import game_engine
from arlq.display import iris_ration_gauge, ration_gauge_segments
from arlq.game_events import IrisRation
from arlq.game_session import GameSession

_PASSABLE = (d.CHAR_FLOOR, d.CHAR_BARRIER, d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN)


def _stand_above_south_wall(session):
    for current in session.floors:
        current.entities.clear()
    d.take_monster_item(session.player, d.ITEM_SWORD_X1_5, "c", sword_uses=99)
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
            assert upper.field[wall_y - 1][x] in (d.CHAR_FLOOR, d.CHAR_BARRIER)
            assert lower.field[1][x] in (d.CHAR_FLOOR, d.CHAR_BARRIER)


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
    x, wall_y = _stand_above_south_wall(session)
    d.clear_player_item(session.player)
    session.step((0, 1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, wall_y - 1)


def test_stage7_sword_opens_shared_stair_and_moves_between_edges():
    session = GameSession(7)
    upper, lower = session.floors[0], session.floors[1]
    x, wall_y = _stand_above_south_wall(session)
    uses = session.player.item_uses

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


def _recruit_iris(session):
    home = session.floors[0]
    iris = next(e for e in home.entities if isinstance(e, d.PartyMember))
    game_engine.stage56.recruit(home, session.player, iris)
    for current in session.floors:
        current.entities[:] = [e for e in current.entities if not isinstance(e, d.Monster)]
    return iris


def _open_move(session):
    field = session.floors[session.floor[0]].field
    for move in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if field[session.player.y + move[1]][session.player.x + move[0]] == d.CHAR_FLOOR:
            return move
    raise AssertionError("player is boxed in")


def test_stage7_starts_at_bridgehead_with_iris_candidate_and_parties():
    session = GameSession(7)
    home = session.floors[0]
    assert home.bridgehead == (session.player.x, session.player.y)
    iris = [e for e in home.entities if isinstance(e, d.PartyMember)]
    assert [member.role for member in iris] == [d.MEMBER_IRIS]
    assert iris[0].rations == d.STAGE7_IRIS_RATIONS
    assert iris[0].escapes == d.STAGE7_IRIS_ESCAPES
    assert not session.player.members
    for current, parties in zip(session.floors, d.STAGE7_PARTIES):
        monsters = Counter((e.tribe.char, e.empowered) for e in current.entities
                           if isinstance(e, d.Monster))
        expected = Counter(member for party in parties for member in party)
        expected[("c", 1)] += d.STAGE7_SWORD_CARRIERS_PER_FLOOR
        assert monsters == expected
    assert session.player.item is None


def test_stage7_defeated_monsters_never_queue_a_respawn():
    session = GameSession(7)
    current = session.floors[0]
    monster = next(e for e in current.entities if isinstance(e, d.Monster))
    queue = Counter()
    game_engine._defeat_monster(monster, current, session.player, [0], [(1, 1)], queue,
                                floors=session.floors, stage_num=7)
    assert not +queue


def test_stage7_iris_uses_rations_then_escapes_to_bridgehead():
    session = GameSession(7)
    iris = _recruit_iris(session)
    for remaining in range(d.STAGE7_IRIS_RATIONS - 1, -1, -1):
        session.player.lp = 1
        result = session.step(_open_move(session))
        assert iris.rations == remaining
        assert not session.iris_rescue_pending
        assert session.player.lp == d.IRIS_RATION_LP
        assert not any(isinstance(event, IrisRation) for event in result.events)

    _, wall_y = _stand_above_south_wall(session)
    session.step((0, 1))
    assert session.floor[0] == 1
    session.player.lp = 1
    session.step(_open_move(session))
    assert session.phase == "playing"
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == session.floors[0].bridgehead
    assert session.checkpoint[0] == session.floors[0].bridgehead
    assert session.player.lp == d.BRIDGEHEAD_RECOVERY_LP
    assert iris.rations == d.STAGE7_IRIS_RATIONS
    assert iris.escapes == d.STAGE7_IRIS_ESCAPES
    assert (iris.x, iris.y) == (session.player.x, session.player.y)


def test_stage7_starving_without_iris_ends_the_game():
    session = GameSession(7)
    for current in session.floors:
        current.entities[:] = [e for e in current.entities if not isinstance(e, d.Monster)]
    session.player.lp = 1
    session.step(_open_move(session))
    assert session.phase == "game_over"


def test_stage7_lp_gauge_counts_iris_rations_until_none_are_left():
    session = GameSession(7)
    assert iris_ration_gauge(session.player) is None
    iris = _recruit_iris(session)
    assert iris_ration_gauge(session.player) == (d.STAGE7_IRIS_RATIONS, d.STAGE7_IRIS_RATIONS)
    iris.rations = 2
    assert iris_ration_gauge(session.player) == (2, d.STAGE7_IRIS_RATIONS)
    iris.rations = 0
    assert iris_ration_gauge(session.player) is None


def test_stage6_iris_keeps_the_plain_lp_gauge():
    player = d.Player(1, 1, 1, d.LP_INIT)
    player.members.append(d.PartyMember(1, 1, d.MEMBER_IRIS))
    assert iris_ration_gauge(player) is None


def test_ration_gauge_segments_split_the_width_with_gaps():
    segments = ration_gauge_segments(100, 3, 5, 2)
    assert [filled for _, _, filled in segments] == [True, True, True, False, False]
    assert segments[0] == (0, 18, True)
    assert segments[-1] == (80, 20, False)
