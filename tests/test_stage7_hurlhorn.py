import pytest

from arlq import defs as d
from arlq import stage7
from arlq.game_events import Hurled, ShardCollected
from arlq.game_session import GameSession
from arlq.trace import TraceRecorder

ROW = 5


def _corridor_session(length=20, trace=None, stage_num=7):
    """Stage 7 (or `stage_num`) on floor 2 with one open row y=ROW,
    x=1..length, and nothing else on the floor. The player stands at x=1."""
    session = GameSession(stage_num, trace=trace)
    session.floor[0] = 1
    session.player.current_floor = 1
    current = session.floors[1]
    current.entities.clear()
    for row in current.field:
        for x in range(len(row)):
            row[x] = d.CHAR_WALL
    for x in range(1, length + 1):
        current.field[ROW][x] = d.CHAR_FLOOR
    session.player.x, session.player.y = 1, ROW
    session.player.lp = 50
    return session, current


def _hurlhorn(current, x, y=ROW):
    monster = d.Monster(x, y, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)
    current.entities.append(monster)
    return monster


def _step_cost(session):
    return d.movement_lp_cost(session.player)


def test_hurlhorn_is_weaker_than_marksman_and_stage7_has_h_prime():
    hurlhorn = d.Monster(0, 0, d.CHAR_TO_MONSTER_TRIBE["h"], empowered=2)
    assert d.CHAR_TO_MONSTER_TRIBE["h"].level < d.CHAR_TO_MONSTER_TRIBE["k"].level
    assert d.monster_variant_label("h", hurlhorn.empowered) == "h'"


def test_losing_to_a_hurlhorn_throws_the_player_on_past_it():
    session, current = _corridor_session()
    hurlhorn = _hurlhorn(current, 3)
    session.player.item = d.ITEM_SWORD_X1_5
    session.player.item_uses = 3
    checkpoint = session.checkpoint[0]
    lp = session.player.lp
    session.step((1, 0))
    session.step((1, 0))
    # Into the Hurlhorn at x=3, then on rightwards to the row's end.
    assert (session.player.x, session.player.y) == (20, ROW)
    assert session.player.lp == lp - 2 * _step_cost(session) - d.HURLHORN_LP_DAMAGE
    assert hurlhorn in current.entities
    assert "h2" in session.player.known_monsters
    # Not a respawn: the item, checkpoint and respawn glow stay as they were.
    assert session.player.item == d.ITEM_SWORD_X1_5
    assert session.checkpoint[0] == checkpoint
    assert current.player_respawn_glow is None


@pytest.mark.parametrize("stage_num", [4, 6, 9])
def test_a_hurlhorn_throws_the_player_on_any_stage(stage_num):
    session, current = _corridor_session(stage_num=stage_num)
    _hurlhorn(current, 3)
    session.step((1, 0))
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (20, ROW)


def test_a_throw_reports_its_flight_for_the_presentation():
    session, current = _corridor_session()
    _hurlhorn(current, 2)
    result = session.step((1, 0))
    assert [event for event in result.events if isinstance(event, Hurled)] == [
        Hurled(1, (1, ROW), (20, ROW))]


def test_a_blocked_throw_reports_no_flight():
    session, current = _corridor_session(length=2)
    _hurlhorn(current, 2)
    result = session.step((1, 0))
    assert not any(isinstance(event, Hurled) for event in result.events)


def test_a_strong_enough_player_defeats_the_hurlhorn():
    session, current = _corridor_session()
    hurlhorn = _hurlhorn(current, 2)
    session.player.level = d.monster_level(hurlhorn)
    session.step((1, 0))
    assert hurlhorn not in current.entities
    assert (session.player.x, session.player.y) == (2, ROW)


def test_blocked_throw_leaves_the_player_in_place_for_1_lp():
    session, current = _corridor_session(length=2)
    _hurlhorn(current, 2)
    lp = session.player.lp
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (1, ROW)
    assert session.player.lp == lp - _step_cost(session) - d.HURLHORN_LP_DAMAGE
    assert "h2" in session.player.known_monsters


def test_throw_follows_the_step_along_a_column():
    session, current = _corridor_session(length=1)
    for y in range(ROW + 1, ROW + 9):
        current.field[y][1] = d.CHAR_FLOOR
    _hurlhorn(current, 1, ROW + 1)
    session.step((0, 1))
    assert (session.player.x, session.player.y) == (1, ROW + 8)


def test_throw_flies_over_hazards_and_stops_before_barricades_stairs_and_characters():
    session, current = _corridor_session()
    _hurlhorn(current, 2)
    current.field[ROW][5] = d.CHAR_CALTROP
    current.field[ROW][9] = d.CHAR_BARRIER
    current.field[ROW][12] = d.CHAR_COLLAPSE
    current.field[ROW][15] = d.CHAR_BARRICADE
    lp = session.player.lp
    floor_before = session.floor[0]
    session.step((1, 0))
    assert session.player.x == 14
    assert session.floor[0] == floor_before
    assert session.player.lp == lp - _step_cost(session) - d.HURLHORN_LP_DAMAGE
    assert current.field[ROW][5] == d.CHAR_CALTROP
    assert current.field[ROW][9] == d.CHAR_BARRIER
    assert current.field[ROW][12] == d.CHAR_COLLAPSE

    session, current = _corridor_session()
    _hurlhorn(current, 2)
    current.field[ROW][8] = d.CHAR_STAIRS_DOWN
    floor_before = session.floor[0]
    session.step((1, 0))
    assert session.player.x == 7
    assert session.floor[0] == floor_before

    session, current = _corridor_session()
    _hurlhorn(current, 2)
    _hurlhorn(current, 10)
    session.step((1, 0))
    # Stops before the second Hurlhorn and is not thrown again.
    assert session.player.x == 9

    # Stops just before either side of a two-cell bridgehead without entering it.
    session, current = _corridor_session()
    current.bridgehead = (10, ROW)
    _hurlhorn(current, 2)
    session.player.lp = 20
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (9, ROW)
    assert session.player.lp < d.BRIDGEHEAD_RECOVERY_LP

    session, current = _corridor_session()
    current.bridgehead = (10, ROW)
    _hurlhorn(current, 19)
    session.player.x, session.player.y = 20, ROW
    session.player.lp = 20
    session.step((-1, 0))
    assert (session.player.x, session.player.y) == (12, ROW)
    assert session.player.lp < d.BRIDGEHEAD_RECOVERY_LP


def test_landing_on_a_barrier_burns_the_player():
    session, current = _corridor_session(length=6)
    _hurlhorn(current, 2)
    current.field[ROW][6] = d.CHAR_BARRIER
    lp = session.player.lp
    session.step((1, 0))
    assert session.player.x == 6
    assert session.player.lp == (lp - _step_cost(session) - d.HURLHORN_LP_DAMAGE
                                 - d.BARRIER_LP_DAMAGE)


def test_landing_on_a_collapse_pit_drops_the_player_to_the_next_floor():
    session, current = _corridor_session(length=6)
    _hurlhorn(current, 2)
    current.field[ROW][6] = d.CHAR_COLLAPSE
    session.floors[2].field[ROW][6] = d.CHAR_FLOOR
    session.floors[2].entities.clear()
    floor_before = session.floor[0]
    session.step((1, 0))
    assert session.floor[0] == floor_before + 1
    assert (session.player.x, session.player.y) == (6, ROW)


def test_landing_on_a_caltrop_applies_it():
    session, current = _corridor_session(length=6)
    _hurlhorn(current, 2)
    current.field[ROW][6] = d.CHAR_CALTROP
    lp = session.player.lp
    session.step((1, 0))
    assert session.player.x == 6
    assert session.player.lp == (lp - _step_cost(session) - d.HURLHORN_LP_DAMAGE
                                 - d.CALTROP_LP_DAMAGE)


def test_landing_on_a_shard_collects_it():
    session, current = _corridor_session(length=6)
    _hurlhorn(current, 2)
    current.entities.append(d.CoreShard(6, ROW))
    shards = session.player.core_shards
    session.step((1, 0))
    assert session.player.x == 6
    assert session.player.core_shards == shards + 1


def test_throw_is_recorded_in_the_trace():
    session, current = _corridor_session(length=6, trace=TraceRecorder({}))
    _hurlhorn(current, 2)
    session.step((1, 0))
    turn = session.trace.turns[-1]
    assert turn["contact"] == {"type": "monster", "id": "h2", "outcome": "hurled",
                               "to": [6, ROW]}
    assert {"source": "hurlhorn"} in turn["damage"]


def test_hurlhorns_prefer_long_vertical_throws():
    for _ in range(5):
        session = GameSession(7)
        for current in session.floors:
            hurlhorns = [e for e in current.entities
                         if isinstance(e, d.Monster) and e.tribe.char == "h"]
            assert len(hurlhorns) == d.STAGE7_HURLHORNS_PER_FLOOR
            for hurlhorn in hurlhorns:
                assert hurlhorn.empowered == 2
                # Alone, never in a party.
                assert all((e.x, e.y) not in (
                    (hurlhorn.x, hurlhorn.y - 1), (hurlhorn.x, hurlhorn.y + 1))
                    for e in current.entities if isinstance(e, d.Monster))
                flights = stage7._hurlhorn_flights(
                    current, (hurlhorn.x, hurlhorn.y), (0, 1))
                assert max(map(len, flights), default=0) >= d.STAGE7_HURLHORN_MIN_FLIGHT


def test_throw_breaks_the_expedition_trail_like_a_respawn():
    session, current = _corridor_session()
    _hurlhorn(current, 3)
    session.step((1, 0))
    session.step((1, 0))
    # Only the cell stepped from and the landing cell: nothing in between.
    assert session.bridgehead_path[-2:] == [(1, (2, ROW)), (1, (20, ROW))]


def test_picking_up_a_shard_reports_it_for_the_presentation():
    session, current = _corridor_session()
    shard = d.CoreShard(2, ROW)
    current.entities.append(shard)
    result = session.step((1, 0))
    assert shard not in current.entities
    assert [event for event in result.events if isinstance(event, ShardCollected)] == [
        ShardCollected(1, (2, ROW), shard.uid)]
