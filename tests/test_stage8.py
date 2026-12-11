"""Stage 8: the placeholder for the tutorial of Stage 9."""

from arlq import defs as d
from arlq import stage8
from arlq.game_session import GameSession


def test_stage8_is_one_screen_with_the_player_on_its_floor():
    floors, player = stage8.build()
    assert len(floors) == 1
    field = floors[0].field
    assert len(field) == d.FIELD_HEIGHT and all(len(row) == d.FIELD_WIDTH for row in field)
    assert field[player.y][player.x] == d.CHAR_FLOOR
    assert floors[0].entities == []


def test_stage8_can_be_played():
    session = GameSession(8, seed_str="1")
    x, y = session.player.x, session.player.y
    session.step((1, 0))
    assert session.phase == "playing"
    assert (session.player.x, session.player.y) == (x + 1, y)
    assert session.view()["stage_roster"] == []
