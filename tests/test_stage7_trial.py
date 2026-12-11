from collections import Counter, deque

import pytest

from arlq import defs as d
from arlq import game_engine
from arlq.display import iris_rations_left
from arlq.game_events import Escaped, IrisRation, PlayerRespawned
from arlq.game_session import GameSession

_PASSABLE = (d.CHAR_FLOOR, d.CHAR_BRIDGEHEAD, d.CHAR_BARRIER, d.CHAR_STAIRS_UP, d.CHAR_STAIRS_DOWN)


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


def test_stage7_adds_wall_spurs_only_from_floor4(monkeypatch):
    from arlq import stage7

    calls = []
    original = stage7._add_wall_spurs

    def record(field, *args):
        before = [row[:] for row in field]
        original(field, *args)
        added = {(x, y) for y, row in enumerate(field) for x, cell in enumerate(row)
                 if cell == d.CHAR_WALL and before[y][x] == d.CHAR_FLOOR}
        calls.append((field, added))

    monkeypatch.setattr(stage7, "_add_wall_spurs", record)
    session = GameSession(7)
    # Earlier generation attempts can be discarded if they have no hidden passage.
    final_fields = {id(floor.field) for floor in session.floors}
    calls = [(field, added) for field, added in calls if id(field) in final_fields]
    assert [field for field, _ in calls] == [floor.field for floor in session.floors[3:]]
    assert any(added for _, added in calls)
    for floor, (_, added) in zip(session.floors[3:], calls):
        assert not added.intersection(floor.up_stairs + floor.down_stairs)


def test_stage7_deep_floors_have_filled_rooms():
    for _ in range(10):
        floors = GameSession(7).floors
        assert len(floors) == 6
        for floor_index, expected in ((4, 1), (5, 2)):
            field = floors[floor_index].field
            filled = 0
            for ty in range(d.TILE_NUM_Y):
                for tx in range(d.TILE_NUM_X):
                    cells = (field[y][x]
                             for y in range(ty * (d.TILE_HEIGHT + 1) + 1,
                                            (ty + 1) * (d.TILE_HEIGHT + 1))
                             for x in range(d.FIELD_X_MARGIN + tx * (d.TILE_WIDTH + 1) + 1,
                                            d.FIELD_X_MARGIN + (tx + 1) * (d.TILE_WIDTH + 1)))
                    filled += all(cell == d.CHAR_WALL for cell in cells)
            assert filled == expected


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
        assert all((i, e.x, e.y) in seen for i, f in enumerate(floors)
                   for e in f.entities if isinstance(e, (d.CoreShard, d.PartyMember)))


def test_stage7_explorer_joins_near_bridgehead_and_crosses_hidden_passage():
    session = GameSession(7)
    passages = [(i, point) for i, current in enumerate(session.floors)
                for point in current.d_gates]
    assert passages
    assert len({i for i, _ in passages}) == len(passages)
    index, (x, y) = passages[0]
    current = session.floors[index]
    home = session.floors[0]
    (explorer,) = [e for floor in session.floors for e in floor.entities
                   if isinstance(e, d.PartyMember) and e.role == d.MEMBER_DUNGEON_EXPLORER]
    assert explorer in home.entities and explorer.origin_floor == 0
    bx, by = home.bridgehead
    ex, ey = explorer.x, explorer.y
    assert abs(ex - bx) + abs(ey - by) <= 7
    assert max(abs(ex - bx), abs(ey - by)) > 1
    iris = session.player.iris
    assert max(abs(ex - iris.x), abs(ey - iris.y)) > 1
    assert current.field[y][x] == d.CHAR_HIDDEN_D_GATE

    start, step = next(
        ((ex - dx, ey - dy), (dx, dy))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
        if home.field[ey - dy][ex - dx] in (d.CHAR_FLOOR, d.CHAR_BARRIER)
    )
    current.entities.clear()
    home.entities[:] = [explorer]
    session.floor[0] = index
    session.player.x, session.player.y = x - 1, y
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (x - 1, y)
    assert explorer not in session.player.members

    session.floor[0] = 0
    session.player.x, session.player.y = start
    session.step(step)
    assert explorer in session.player.members
    session.floor[0] = index
    session.player.x, session.player.y = x - 1, y
    session.view()
    assert current.field[y][x] == d.CHAR_D_GATE
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (x, y)
    session.step((1, 0))
    assert (session.player.x, session.player.y) == (x + 1, y)
    assert session.floor[0] == index


def test_stage7_cat_joins_near_bridgehead_and_replaced_member_can_rejoin():
    session = GameSession(7)
    home = session.floors[0]
    members = {e.role: e for e in home.entities if isinstance(e, d.PartyMember)}
    iris = session.player.iris
    explorer = members[d.MEMBER_DUNGEON_EXPLORER]
    cat = members[d.MEMBER_YAWNING_CAT]
    bx, by = home.bridgehead
    assert cat.origin_floor == 0
    assert abs(cat.x - bx) + abs(cat.y - by) <= 7
    assert all(max(abs(cat.x - x), abs(cat.y - y)) > 1
               for x, y in (home.bridgehead, (iris.x, iris.y), (explorer.x, explorer.y)))

    home.entities[:] = list(members.values())
    for member in (explorer, cat, explorer):
        x, y = member.x, member.y
        dx, dy = next((dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                      if home.field[y - dy][x - dx] in (d.CHAR_FLOOR, d.CHAR_BARRIER))
        session.player.x, session.player.y = x - dx, y - dy
        session.step((dx, dy))
        assert member in session.player.members
        assert member not in home.entities

    assert session.player.members == [iris, explorer]
    assert cat in home.entities and session.player.known_member_floors[cat.role] == 1


def test_stage7_rogue_joins_near_bridgehead_and_breaks_golem_wall():
    session = GameSession(7)
    home = session.floors[0]
    (rogue,) = [e for e in home.entities
                if isinstance(e, d.PartyMember) and e.role == d.MEMBER_ROGUE]
    bx, by = home.bridgehead
    x, y = rogue.x, rogue.y
    assert rogue.origin_floor == 0
    assert abs(x - bx) + abs(y - by) <= 7
    assert not game_engine.bridgehead.in_bridgehead(home, (x, y))

    home.entities[:] = [rogue]
    dx, dy = next((dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                  if home.field[y - dy][x - dx] in (d.CHAR_FLOOR, d.CHAR_BARRIER))
    session.player.x, session.player.y = x - dx, y - dy
    session.step((dx, dy))
    assert rogue in session.player.members

    home.field[y - dy][x - dx] = d.CHAR_GOLEM_WALL
    session.step((-dx, -dy))
    assert (session.player.x, session.player.y) == (x - dx, y - dy)
    assert home.field[y - dy][x - dx] == d.CHAR_FLOOR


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


def test_stage7_stepping_sideways_onto_a_seam_stair_keeps_the_floor():
    session = GameSession(7, seed_str="stairs-sideways")
    upper, lower = session.floors[:2]
    for each in session.floors:
        each.entities[:] = [e for e in each.entities if not isinstance(e, d.Monster)]
    x, y = next(
        (sx, sy) for sx, sy in upper.down_stairs
        if (sx + 1, sy) in upper.down_stairs and upper.field[sy - 1][sx] == d.CHAR_FLOOR
    )
    session.player.x, session.player.y = x, y - 1

    session.step((0, 1))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)

    session.step((1, 0))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x + 1, 0)

    session.step((-1, 0))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)

    session.step((0, 1))
    session.step((0, -1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, y)

    session.step((1, 0))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x + 1, y)


def test_stage7_pushing_out_from_a_seam_stair_crosses_to_the_other_floor():
    session = GameSession(7, seed_str="stairs-push")
    upper = session.floors[0]
    for each in session.floors:
        each.entities[:] = [e for e in each.entities if not isinstance(e, d.Monster)]
    x, y = next((sx, sy) for sx, sy in upper.down_stairs
                if upper.field[sy - 1][sx] == d.CHAR_FLOOR)
    session.player.x, session.player.y = x, y - 1

    session.step((0, 1))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)

    session.step((0, -1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, y)

    session.step((0, 1))
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)

    session.step((0, -1))
    session.step((0, -1))
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == (x, y - 1)


def _iris_without_monsters(session):
    for current in session.floors:
        current.entities[:] = [e for e in current.entities if not isinstance(e, d.Monster)]
    return session.player.iris


def _open_move(session):
    """A step onto plain floor that does not enter the bridgehead (which
    would refill Iris's supplies)."""
    current = session.floors[session.floor[0]]
    for move in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        point = (session.player.x + move[0], session.player.y + move[1])
        if (current.field[point[1]][point[0]] == d.CHAR_FLOOR
                and not game_engine.bridgehead.in_bridgehead(current, point)):
            return move
    raise AssertionError("player is boxed in")


def test_stage7_starts_at_bridgehead_with_iris_in_party():
    session = GameSession(7)
    home = session.floors[0]
    assert home.bridgehead == (session.player.x, session.player.y)
    iris = session.player.iris
    assert iris.role == d.MEMBER_IRIS_V2 and iris not in home.entities
    assert (iris.x, iris.y) == home.bridgehead
    assert iris.role in session.player.joined_members
    assert iris.rations == d.STAGE7_IRIS_RATIONS
    assert iris.escapes == d.STAGE7_IRIS_ESCAPES
    assert session.player.members == [iris]
    for current, parties in zip(session.floors, d.STAGE7_PARTIES):
        monsters = Counter((e.tribe.char, e.empowered) for e in current.entities
                           if isinstance(e, d.Monster))
        expected = Counter(member for party in parties for member in party)
        expected[("c", 1)] += d.STAGE7_SWORD_CARRIERS_PER_FLOOR
        expected[("h", 2)] += d.STAGE7_HURLHORNS_PER_FLOOR
        assert not expected - monsters
        assert {char for char, _ in monsters - expected} <= {
            char for char, _ in expected} | {char for char, _ in d.STAGE7_SCATTERED_MONSTERS}
    assert session.player.item is None


def test_stage7_new_floor_route_scatters_waiting_members_except_iris(monkeypatch):
    from arlq import stage6

    session = GameSession(7, seed_str="iris-return")
    home, lower = session.floors[:2]
    iris = session.player.iris
    session.player.members.remove(iris)
    iris.x, iris.y = 2, 2
    iris.origin_floor = 1
    iris.rations = 2
    lower.entities.append(iris)
    explorer = next(e for e in home.entities
                    if isinstance(e, d.PartyMember) and e.role == d.MEMBER_DUNGEON_EXPLORER)
    session.player.known_member_floors[explorer.role] = 1
    destination = len(session.floors) - 1
    scatter_floors = []

    def choose(options):
        if isinstance(options[0][1], list):
            option = next(entry for entry in options if entry[0] == destination)
            scatter_floors.append(option[0])
            return option
        return options[0]

    monkeypatch.setattr(stage6.rand, "choice", choose)
    x, y = home.down_stairs[0]
    session.player.x, session.player.y = x, y - 1
    home.entities[:] = [entity for entity in home.entities if not isinstance(entity, d.Monster)]

    session.step((0, 1))

    assert session.floor[0] == 1
    assert iris in home.entities and iris not in lower.entities
    assert stage6.tile_at((iris.x, iris.y)) == stage6.tile_at(home.bridgehead)
    assert iris.origin_floor == 0 and session.player.known_member_floors[iris.role] == 1
    assert iris.rations == 2
    assert explorer in session.floors[destination].entities and explorer not in home.entities
    assert explorer.origin_floor == destination
    assert explorer.role not in session.player.known_member_floors
    assert scatter_floors == [destination] * 3

    session.step((0, -1))
    assert session.floor[0] == 0
    assert scatter_floors == [destination] * 3


def test_stage7_floor_transition_keeps_recruited_iris_in_party():
    session = GameSession(7, seed_str="iris-follows")
    iris = _iris_without_monsters(session)
    x, y = session.floors[0].down_stairs[0]
    session.player.x, session.player.y = x, y - 1
    iris.x, iris.y = x, y - 1

    session.step((0, 1))

    assert session.floor[0] == 1
    assert iris in session.player.members
    assert all(iris not in floor.entities for floor in session.floors)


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
    iris = _iris_without_monsters(session)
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
    session.player.core_shards = session.player.core_shards_since_escape = 1
    session.player.lp = 1
    session.step(_open_move(session))
    assert 1 in session.last_expedition_path
    assert session.last_expedition_path[1]
    assert session.view(1)["loop_trail_markers"] == session.last_expedition_path[1]
    assert session.view(1)["floor_view"]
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
    session.player.members.clear()
    for current in session.floors:
        current.entities[:] = [e for e in current.entities if not isinstance(e, d.Monster)]
    session.player.lp = 1
    session.step(_open_move(session))
    assert session.phase == "game_over"


def test_stage7_shows_iris_rations_left_beside_the_lp_gauge():
    session = GameSession(7)
    iris = session.player.iris
    assert iris_rations_left(session.player) == d.STAGE7_IRIS_RATIONS
    iris.rations = 2
    assert iris_rations_left(session.player) == 2
    iris.rations = 0
    assert iris_rations_left(session.player) == 0


def test_stage6_iris_shows_no_ration_dots():
    player = d.Player(1, 1, 1, d.LP_INIT)
    player.members.append(d.PartyMember(1, 1, d.MEMBER_IRIS))
    assert iris_rations_left(player) == 0


def test_stage7_low_lp_is_not_flagged_under_the_player_while_rations_remain():
    from arlq.display import player_appearance

    session = GameSession(7)
    iris = _iris_without_monsters(session)
    for lp in (d.LP_WARNING_THRESHOLD, d.LP_LOW_THRESHOLD, 1):
        session.player.lp = lp
        assert player_appearance(session.player)[1] is None
    iris.rations = 0
    session.player.lp = d.LP_LOW_THRESHOLD
    assert player_appearance(session.player)[1] == "red"
    session.player.lp = d.LP_WARNING_THRESHOLD
    assert player_appearance(session.player)[1] == "yellow"


def test_stage7_lp_gauge_stays_white_while_rations_remain():
    from arlq.display import lp_gauge_tone

    session = GameSession(7)
    iris = _iris_without_monsters(session)
    session.player.lp = d.LP_LOW_THRESHOLD
    assert lp_gauge_tone(session.player) is None
    iris.rations = 0
    assert lp_gauge_tone(session.player) == "red"
    session.player.lp = d.player_lp_max(session.player) + 1
    assert lp_gauge_tone(session.player) == "blue"


def test_stage7_places_at_most_one_empowered_vortex_per_floor():
    session = GameSession(7)
    for current in session.floors:
        assert sum(isinstance(e, d.Monster) and e.tribe.char == "V" and e.empowered == 2
                   for e in current.entities) <= 1


def _special(char, rank):
    from arlq import stage56

    return stage56.special_monster(d.Monster(0, 0, d.CHAR_TO_MONSTER_TRIBE[char], rank))


def test_stage7_strength_gauge_matches_all_placed_monster_variants():
    session = GameSession(7)
    actual = {d.monster_variant_label(e.tribe.char, e.empowered)
              for floor in session.floors for e in floor.entities
              if isinstance(e, d.Monster)}
    for floor_index in range(len(session.floors)):
        roster = session.view(floor_index)["stage_roster"]
        assert {tribe.char for tribe in roster} == actual
        assert {tribe.char for tribe in roster if "'" in tribe.char or '"' in tribe.char} == {"V'", "h'"}
        assert [tribe.level for tribe in roster] == sorted(
            (tribe.level for tribe in roster), reverse=True)


def test_stage7_floors_share_one_monster_lineup_plus_floor1_amoebas():
    lineup = Counter({("a", 1): 8, ("A", 1): 1, ("b", 1): 4, ("B", 1): 1, ("c", 1): 3,
                      ("k", 1): 2, ("E", 1): 2, ("d", 1): 4, ("g", 1): 2})
    for _ in range(5):
        session = GameSession(7)
        scattered = []
        for index, current in enumerate(session.floors):
            monsters = Counter((e.tribe.char, e.empowered) for e in current.entities
                               if isinstance(e, d.Monster))
            base = lineup + Counter({("h", 2): d.STAGE7_HURLHORNS_PER_FLOOR}) + (
                Counter({("a", 1): 4}) if index == 0 else Counter())
            extra = {key: n for key, n in monsters.items() if key not in base}
            if index == 0:
                assert not extra
            else:
                assert len(extra) in (1, 2)
            for key, count in extra.items():
                assert count == 1 if _special(*key) else count in (1, 2)
                scattered.append(key)
            for key, count in base.items():
                if key == ("k", 1):
                    assert 3 <= monsters[key] <= (3 if index == 0 else 4)
                elif (index == 0 or key in (("a", 1), ("B", 1), ("E", 1), ("g", 1), ("h", 2))
                        or _special(*key)):
                    assert monsters[key] == count
                else:
                    assert count <= monsters[key] <= 2 * count
        assert sorted(scattered) == sorted(d.STAGE7_SCATTERED_MONSTERS)
        assert sorted(len(extra) for extra in (
            {k for k in Counter((e.tribe.char, e.empowered) for e in f.entities
                                if isinstance(e, d.Monster))
             if k not in lineup and k != ("h", 2)}
            for f in session.floors[1:])) == [1, 1, 1, 1, 2]


def test_stage7_lone_monsters_pair_up_from_floor2():
    from arlq import stage56

    sizes = Counter()
    for _ in range(10):
        session = GameSession(7)
        for index, current in enumerate(session.floors):
            seen = set()
            for e in current.entities:
                if not isinstance(e, d.Monster) or e.uid in seen:
                    continue
                party = stage56.monster_party(current, e)
                seen.update(m.uid for m in party)
                assert len({(m.tribe.char, m.empowered) for m in party}) == 1
                if index == 0 or e.tribe.char == "a":
                    continue
                if stage56.special_monster(e):
                    assert len(party) == 1
                else:
                    sizes[len(party)] += 1
    assert sizes[1] and sizes[2]
    assert set(sizes) == {1, 2}


def test_stage7_marksmen_pair_diagonally_instead_of_forming_parties():
    from arlq import stage56

    diagonal_pairs = 0
    for _ in range(10):
        session = GameSession(7)
        for index, current in enumerate(session.floors):
            marksmen = [e for e in current.entities
                        if isinstance(e, d.Monster) and e.tribe.char == "k"]
            assert 3 <= len(marksmen) <= (3 if index == 0 else 4)
            for k in marksmen:
                assert len(stage56.monster_party(current, k)) == 1
            diagonal_pairs += sum(
                abs(a.x - b.x) == 1 and abs(a.y - b.y) == 1
                for i, a in enumerate(marksmen) for b in marksmen[i + 1:])
    assert diagonal_pairs


def test_stage7_skips_extra_marksman_when_no_cell_is_available(monkeypatch):
    from arlq import stage7

    place_party = stage7._place_party

    def block_optional_placement(current, roster, **kwargs):
        if kwargs.get("required") is False:
            kwargs["avoid"] = {(x, y) for y, row in enumerate(current.field)
                               for x in range(len(row))}
        place_party(current, roster, **kwargs)

    monkeypatch.setattr(stage7, "_place_party", block_optional_placement)
    monkeypatch.setattr(stage7, "_maybe_pair", lambda roster: roster)
    session = GameSession(7)
    for current in session.floors:
        assert sum(isinstance(e, d.Monster) and e.tribe.char == "k"
                   for e in current.entities) == 2


def _shards(session):
    return [(index, e) for index, current in enumerate(session.floors)
            for e in current.entities if isinstance(e, d.CoreShard)]


def test_stage7_places_six_shards_away_from_the_bridgehead_and_each_other():
    floors_used = Counter()
    for _ in range(20):
        session = GameSession(7)
        shards = _shards(session)
        assert len(shards) == d.STAGE7_CORE_SHARDS
        assert session.player.core_shards_needed == d.STAGE7_CORE_SHARDS
        bx, by = session.floors[0].bridgehead
        for index, shard in shards:
            floors_used[index] += 1
            assert session.floors[index].field[shard.y][shard.x] == d.CHAR_FLOOR
            if index == 0:
                assert abs(shard.x - bx) + abs(shard.y - by) >= d.STAGE7_SHARD_BRIDGEHEAD_DISTANCE
        for index, a in shards:
            for other_index, b in shards:
                if a is not b and index == other_index:
                    assert abs(a.x - b.x) + abs(a.y - b.y) >= d.STAGE7_SHARD_SPACING
    assert len(floors_used) == d.STAGE7_FLOORS


def test_stage7_shards_are_drawn_as_core_marks():
    from arlq import display

    session = GameSession(7)
    _, shard = _shards(session)[0]
    glyphs = display.revealed_entity_glyphs(shard, set(), False, 1, None)
    assert [g.char for g in glyphs] == ["(", "*", ")"]


def test_stage7_collecting_every_shard_wins():
    session = GameSession(7)
    for current in session.floors:
        current.entities[:] = [e for e in current.entities if not isinstance(e, d.Monster)]
    for count, (index, shard) in enumerate(_shards(session), start=1):
        session.floor[0] = index
        session.player.current_floor = index
        session.player.x, session.player.y = shard.x - 1, shard.y
        session.floors[index].field[shard.y][shard.x - 1] = d.CHAR_FLOOR
        session.step((1, 0))
        assert session.player.core_shards == count
    assert session.player.stage_won
    assert session.phase == "game_over"
    assert session.outcome == "win"


def test_stage7_escape_without_a_new_shard_ends_the_mission():
    session = GameSession(7)
    _iris_without_monsters(session)
    iris = session.player.members[0]
    iris.rations = 0
    session.step(_open_move(session))
    home_route_point = (session.player.x, session.player.y)
    _stand_above_south_wall(session)
    session.step((0, 1))
    assert session.floor[0] == 1
    session.player.lp = 1
    session.step(_open_move(session))
    assert session.phase == "game_over"
    assert session.outcome == "lose"
    assert session.mission_dismissed
    # Iris.v2 still takes the player home first: no collapse on the spot.
    assert session.floor[0] == 0
    assert (session.player.x, session.player.y) == session.floors[0].bridgehead
    assert session.player.lp > 0
    assert home_route_point in session.view()["loop_trail_markers"]


def test_stage7_escape_after_a_new_shard_resets_the_count():
    session = GameSession(7)
    _iris_without_monsters(session)
    iris = session.player.members[0]
    session.player.core_shards = session.player.core_shards_since_escape = 1
    iris.rations = 0
    _stand_above_south_wall(session)
    session.step((0, 1))
    session.player.lp = 1
    session.step(_open_move(session))
    assert session.phase == "playing"
    assert session.floor[0] == 0
    assert session.player.core_shards_since_escape == 0
    iris.rations = 0
    session.player.lp = 1
    session.step(_open_move(session))
    assert session.phase == "game_over" and session.mission_dismissed


def test_stage7_escape_reports_where_it_was_cast():
    session = GameSession(7)
    _iris_without_monsters(session)
    session.player.core_shards = session.player.core_shards_since_escape = 1
    session.player.members[0].rations = 0
    _stand_above_south_wall(session)
    session.step((0, 1))
    session.player.lp = 1
    dx, dy = _open_move(session)
    cast_at = (session.player.x + dx, session.player.y + dy)
    result = session.step((dx, dy))
    assert session.floor[0] == 0
    assert [event for event in result.events if isinstance(event, Escaped)] == [
        Escaped(1, cast_at)]


def test_stage7_expedition_trail_persists_and_is_replaced_on_return(monkeypatch):
    monkeypatch.setattr(d, "STAGE7_TRAIL_MIN_DISTANCE", 0)
    session = GameSession(7)
    iris = _iris_without_monsters(session)
    session.player.core_shards = session.player.core_shards_since_escape = 1
    move = _open_move(session)
    session.step(move)
    first_point = (session.player.x, session.player.y)
    session.step((-move[0], -move[1]))
    assert session.bridgehead_path == []
    assert session.last_expedition_path == {0: {first_point}}
    assert session.view()["dim_trail_markers"] == {first_point}

    session.turn += d.LOOP_TRAIL_TURNS + 1
    assert first_point in session.view()["loop_trail_markers"]

    session.step(move)
    assert (0, first_point) in session.bridgehead_path
    assert session.last_expedition_path == {0: {first_point}}
    iris.rations = 0
    session.player.lp = 1
    session.step(_open_move(session))

    assert session.phase == "playing"
    assert first_point in session.view()["loop_trail_markers"]
    assert session.bridgehead_path == []
    assert len(session.last_expedition_path[0]) == 2
    session.turn += d.LOOP_TRAIL_TURNS + 1
    assert session.view()["loop_trail_markers"] == session.last_expedition_path[0]


def test_stage7_loop_trail_does_not_replace_last_expedition():
    session = GameSession(7)
    session.last_expedition_path = {0: {(3, 3)}}
    session.loop_trail_by_floor = {0: {(4, 4)}}
    session.loop_trail_expires_at = session.turn + d.LOOP_TRAIL_TURNS
    assert session.view()["loop_trail_markers"] == {(3, 3), (4, 4)}
    session.turn = session.loop_trail_expires_at
    assert session.view()["loop_trail_markers"] == {(3, 3)}


def test_stage7_short_trip_keeps_the_previous_trail():
    session = GameSession(7)
    x, y = session.floors[0].bridgehead
    previous = {0: {(3, 3)}}
    session.last_expedition_path = {0: set(previous[0])}
    session.last_expedition_dark = {0: {(3, 3)}}
    # Measured from the nearer of the bridgehead's two cells.
    short = [(x + 1 + step, y) for step in range(1, d.STAGE7_TRAIL_MIN_DISTANCE)]
    session.bridgehead_path = [(0, point) for point in short + short[-2::-1]]
    session._finish_expedition()
    assert session.bridgehead_path == []
    assert session.last_expedition_path == previous
    assert session.last_expedition_dark == {0: {(3, 3)}}

    far = [(x + 1 + step, y) for step in range(1, d.STAGE7_TRAIL_MIN_DISTANCE + 1)]
    session.bridgehead_path = [(0, point) for point in far + far[-2::-1]]
    session._finish_expedition()
    assert session.last_expedition_path == {0: set(far)}


def test_stage7_colour_switches_after_last_visit_to_farthest_point(monkeypatch):
    monkeypatch.setattr(d, "STAGE7_TRAIL_MIN_DISTANCE", 0)
    session = GameSession(7)
    x, y = session.floors[0].bridgehead
    near, far = (x, y + 1), (x, y + 2)
    session.bridgehead_path = [(0, point) for point in (near, far, near, far, near)]
    session._finish_expedition()
    assert session.last_expedition_path == {0: {near, far}}
    assert session.view()["dim_trail_markers"] == {far}


def test_stage7_return_uses_adjacent_history_cells_and_requires_a_complete_route(monkeypatch):
    monkeypatch.setattr(d, "STAGE7_TRAIL_MIN_DISTANCE", 0)
    session = GameSession(7)
    floor = session.floors[0]
    x, y = floor.bridgehead
    near, start, detour = (x, y + 1), (x, y + 2), (x + 1, y + 2)
    for px, py in (near, start, detour):
        floor.field[py][px] = d.CHAR_FLOOR
    # Consecutive entries jump over a square, but both squares of the
    # shorter connected walk occur in the expedition's history.
    session.bridgehead_path = [(0, point) for point in (near, detour, start, detour)]
    session._finish_expedition()
    session.player.x, session.player.y = start
    assert session.return_direction() == (0, -1)
    session.last_expedition_path[0].remove(near)
    assert session.return_direction() is None


def _steps_to_cell_off_bridgehead_edge(session):
    """Two steps over plain floor outside the bridgehead whose second ends
    on a cell not touching it, so the return walk from there must go back
    over the trail instead of straight into the bridgehead."""
    current = session.floors[session.floor[0]]
    in_bridgehead = game_engine.bridgehead.in_bridgehead
    moves = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def open_point(point):
        return (current.field[point[1]][point[0]] == d.CHAR_FLOOR
                and not in_bridgehead(current, point))

    start = (session.player.x, session.player.y)
    for first in moves:
        near = (start[0] + first[0], start[1] + first[1])
        if not open_point(near):
            continue
        for second in moves:
            target = (near[0] + second[0], near[1] + second[1])
            if open_point(target) and not any(
                    in_bridgehead(current, (target[0] + dx, target[1] + dy))
                    for dx, dy in moves):
                return first, second
    raise AssertionError("no cell two steps off the bridgehead's edge")


def test_stage7_respawn_and_return_spell_include_both_ends_in_history(monkeypatch):
    monkeypatch.setattr(d, "STAGE7_TRAIL_MIN_DISTANCE", 0)
    session = GameSession(7)
    iris = _iris_without_monsters(session)
    move, target_move = _steps_to_cell_off_bridgehead_edge(session)
    session.step(move)
    near = (session.player.x, session.player.y)
    target = (near[0] + target_move[0], near[1] + target_move[1])
    landing = (near[0], near[1] + 2)

    def respawn(move, floors, player, floor, *args, events, **kwargs):
        player.x, player.y = landing
        events.append(PlayerRespawned(floor[0], target, landing))

    with monkeypatch.context() as patch:
        patch.setattr(game_engine, "_process_multi_floor_turn", respawn)
        session.step(target_move, collect_events=False)
        iris.rations = 0
        session.player.core_shards_since_escape = 1
        session.player.lp = 1
        patch.setattr(game_engine, "_process_multi_floor_turn", lambda *a, **kw: None)
        session.step((1, 0))

    assert session.last_expedition_path == {0: {near, target, landing}}
    session.player.x, session.player.y = target
    direction = session.return_direction()
    assert (target[0] + direction[0], target[1] + direction[1]) in {near, landing}


def test_stage7_return_walk_crosses_seam_stairs(monkeypatch):
    monkeypatch.setattr(d, "STAGE7_TRAIL_MIN_DISTANCE", 0)
    session = GameSession(7)
    x, wall_y = _stand_above_south_wall(session)
    home = (x, wall_y - 1)
    session.floors[0].bridgehead = home
    session.step((0, 1))
    assert session.floor[0] == 1
    session.step((0, -1))
    session.step((0, -1))
    assert session.floor[0] == 0
    assert session.last_expedition_path
    session.step((0, 1))
    for destination in ((0, (x, wall_y)), (0, home)):
        move = session.return_direction()
        assert move == (0, -1)
        assert session.step(move).consumed
        assert (session.floor[0], (session.player.x, session.player.y)) == destination


def test_stage7_return_key_runs_through_the_normal_game_loop(monkeypatch):
    from types import SimpleNamespace

    session = GameSession(7)
    _iris_without_monsters(session)
    floor = session.floors[0]
    x, y = floor.bridgehead
    expected, start = (x, y + 1), (x, y + 2)
    for px, py in (expected, start):
        floor.field[py][px] = d.CHAR_FLOOR
    session.last_expedition_path = {0: {expected, start}}
    session.player.x, session.player.y = start
    before = session.turn

    import arlq.game_session
    monkeypatch.setattr(arlq.game_session, "GameSession", lambda *args, **kwargs: session)
    keys = iter(["b", None])
    ui = SimpleNamespace(
        draw_stage=lambda **view: None,
        input_direction=keys.__next__,
    )
    game_engine.run_game(ui, "stage7-return", stage_num=7)
    assert (session.player.x, session.player.y) == expected
    assert session.turn == before + 1


def test_stage7_iris_v2_speaks_only_at_key_moments(monkeypatch):
    from arlq import iris_v2

    spoken = []
    original = iris_v2.line
    monkeypatch.setattr(iris_v2, "line", lambda category, rng=None: (
        spoken.append(category), original(category, rng))[1])
    session = GameSession(7)
    _iris_without_monsters(session)
    ticks, objective = d.STAGE_START_MESSAGES[7]
    objective = game_engine.trp(objective, 1)
    for _ in range(ticks):
        session.advance_message()
        assert session.view()["message"] == objective
    assert not spoken
    session.advance_message()
    assert spoken == ["join"]
    assert any(text in session.message[1]
               for lines in iris_v2.LINES.values() for text in lines["join"])

    for _ in range(40):
        session.step(_open_move(session))
    assert spoken == ["join"]  # no chatter while walking

    for remaining in range(d.STAGE7_IRIS_RATIONS - 1, -1, -1):
        session.player.lp = 1
        session.step(_open_move(session))
    assert spoken == ["join"] + ["ration"] * (d.STAGE7_IRIS_RATIONS - 1) + ["rations_out"]

    session.player.core_shards_since_escape = 1
    session.player.lp = 1
    session.step(_open_move(session))
    assert spoken[-1] == "escape"
    assert session.phase == "playing"


def test_iris_v2_lines_cover_every_category_in_both_languages():
    from arlq import iris_v2

    assert set(iris_v2.LINES["en"]) == set(iris_v2.LINES["ja"])
    assert all(iris_v2.LINES["ja"][category] for category in iris_v2.LINES["en"])


def test_stage7_status_line_shows_shards_between_turn_and_level():
    from arlq import display

    session = GameSession(7)
    player = session.player
    assert "TURN: 0  (*): 0/6  LVL:" in display.status_prefix(player, 7, 0)
    assert display.expedition_shard_label(player, 7) == ""
    player.core_shards, player.core_shards_since_escape = 3, 1
    assert "(*): 3/6" in display.status_prefix(player, 7, 0)
    assert display.expedition_shard_label(player, 7) == "[(*)]"
    player.core_shards_since_escape = 2
    assert display.expedition_shard_label(player, 7) == "[(*)x2]"
    assert display.expedition_shard_label(player, 6) == ""


def test_stage7_floor_preview_changes_view_without_moving_player():
    from types import SimpleNamespace

    draws = []
    moves = iter([(0, 1), (0, -1), None])
    ui = SimpleNamespace(
        draw_stage=lambda **view: draws.append(view),
        input_direction=moves.__next__,
        shift_direction=True,
        map_mode=False,
    )
    game_engine.run_game(ui, "stage7-floor-preview", stage_num=7)

    assert [view["floor_label"] for view in draws] == [f"1/{d.STAGE7_FLOORS}", f"2/{d.STAGE7_FLOORS}",
                                                        f"1/{d.STAGE7_FLOORS}"]
    assert [view["floor_view"] for view in draws] == [False, True, False]
    assert all(view["player"].current_floor == 0 for view in draws)
    assert not any(map(any, draws[1]["cur_torched"]))


@pytest.mark.parametrize("stage_num", [7, 9])
def test_cleared_caltrop_on_a_seam_reopens_as_the_shared_stair(stage_num):
    session = GameSession(stage_num)
    upper, lower = session.floors[0], session.floors[1]
    x, wall_y = _stand_above_south_wall(session)
    d.clear_player_item(session.player)
    upper.field[wall_y][x] = d.CHAR_CALTROP
    lp = session.player.lp

    session.step((0, 1))
    assert session.player.lp < lp
    assert upper.field[wall_y][x] == d.CHAR_STAIRS_DOWN
    assert lower.field[0][x] == d.CHAR_STAIRS_UP
    assert (x, wall_y) in upper.down_stairs
    assert (x, 0) in lower.up_stairs
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)


@pytest.mark.parametrize("stage_num", [7, 9])
def test_rogue_breaking_a_golem_wall_on_a_seam_opens_the_shared_stair(stage_num):
    session = GameSession(stage_num)
    upper, lower = session.floors[0], session.floors[1]
    x, wall_y = _stand_above_south_wall(session)
    d.clear_player_item(session.player)
    session.player.members.append(
        d.PartyMember(0, 0, d.MEMBER_ROGUE)
    )
    upper.field[wall_y][x] = d.CHAR_GOLEM_WALL

    session.step((0, 1))
    assert upper.field[wall_y][x] == d.CHAR_STAIRS_DOWN
    assert lower.field[0][x] == d.CHAR_STAIRS_UP
    assert (x, wall_y) in upper.down_stairs
    assert (x, 0) in lower.up_stairs
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)


@pytest.mark.parametrize("stage_num", [7, 9])
def test_pegasus_landing_on_a_seam_golem_wall_opens_the_shared_stair(stage_num):
    session = GameSession(stage_num)
    upper, lower = session.floors[0], session.floors[1]
    x, wall_y = _stand_above_south_wall(session)
    d.clear_player_item(session.player)
    start_y = wall_y - d.PEGASUS_STEP_Y
    for y in range(start_y, wall_y):
        upper.field[y][x] = d.CHAR_FLOOR
    upper.field[start_y + 1][x] = d.CHAR_WALL
    upper.field[wall_y][x] = d.CHAR_GOLEM_WALL
    session.player.members.append(d.PartyMember(0, 0, d.MEMBER_ROGUE))
    session.player.fairy = d.Fairy(0, 0, d.CHAR_TO_FAIRY_TRIBE["p"], origin_floor=0)
    session.player.x, session.player.y = x, start_y

    session.step((0, 1))
    assert upper.field[wall_y][x] == d.CHAR_STAIRS_DOWN
    assert lower.field[0][x] == d.CHAR_STAIRS_UP
    assert session.floor[0] == 1
    assert (session.player.x, session.player.y) == (x, 0)
