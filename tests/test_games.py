"""Setting up BeamNG for our wheel, on made-up game folders."""
import json

import pytest

from openvelocity.games import BeamNG, GameProblem

STOCK = {"bindings": [{"action": "steering", "control": "xaxis", "angle": 900, "isForceEnabled": True, "ffb": {"forceCoef": 321}},
                      {"action": "brake", "control": "ryaxis"}, {"action": "horn", "control": "button4"},
                      {"action": "shiftUp", "control": "button5"}],
         "devicetype": "joystick", "name": "stock", "vidpid": "707710F5", "version": 1}
BY_HAND = {"bindings": [{"action": "steering", "control": "xaxis", "isForceEnabled": True}, {"action": "lights", "control": "button5"}]}


@pytest.fixture
def pc(tmp_path):
    shut = {"open": False}
    steam, other = tmp_path / "steam", tmp_path / "games"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text('"0" { "path" "%s" }' % str(other).replace("\\", "\\\\"))
    maps = other / "steamapps/common/BeamNG.drive/settings/inputmaps"
    maps.mkdir(parents=True)
    (maps / "707710f5.json").write_text(json.dumps(STOCK))
    own = tmp_path / "local/BeamNG/BeamNG.drive/current/settings/inputmaps"
    own.parent.mkdir(parents=True)
    game = BeamNG(lambda: steam, tmp_path / "local", lambda: shut["open"])
    return game, own / "00011209.diff", maps, shut


def binds(path):
    return {b["control"]: b for b in json.loads(path.read_text())["bindings"]}


def test_a_new_player_gets_the_stock_wheels_binds_and_force(pc):
    game, mine, *_ = pc
    assert game.state() == {"found": True, "ready": False}
    game.set_up()
    assert binds(mine) == {b["control"]: b for b in STOCK["bindings"]}
    assert json.loads(mine.read_text())["vidpid"] == "00011209" and game.state()["ready"]


def test_own_buttons_stay_and_a_steering_bind_made_by_hand_is_replaced(pc):
    game, mine, *_ = pc
    mine.parent.mkdir()
    mine.write_text(json.dumps(BY_HAND))
    assert not game.state()["ready"]
    game.set_up()
    now = binds(mine)
    assert now["xaxis"]["ffb"]["forceCoef"] == 321 and now["button5"]["action"] == "lights" and now["button4"]["action"] == "horn"
    kept = mine.with_name("00011209.diff.before-openvelocity")
    game.set_up()
    assert json.loads(kept.read_text()) == BY_HAND, "the player's first file, not ours"


def test_nothing_changes_when_it_cant_work(pc):
    game, mine, maps, shut = pc
    shut["open"] = True
    with pytest.raises(GameProblem, match="Close BeamNG"):
        game.set_up()
    shut["open"] = False
    (maps / "707710f5.json").write_text('{"bindings": []}')
    with pytest.raises(GameProblem, match="looks different"):
        game.set_up()
    (maps / "707710f5.json").unlink()
    assert not game.state()["found"]
    with pytest.raises(GameProblem, match="wasn't found"):
        game.set_up()
    assert not mine.exists()
