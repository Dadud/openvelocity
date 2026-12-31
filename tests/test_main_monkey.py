"""Random use of the simulated wheel (tests/monkey.py). Every run found to fail is kept in monkey_found/."""
import json
from pathlib import Path

import pytest

import monkey
from test_firmware_checks import altered
from test_main_firmware import image  # noqa: F401

FOUND = sorted((Path(__file__).parent / "monkey_found").glob("*.json"))


def failure(image, steps):  # noqa: F811
    """What broke, and the shortest list of steps that still breaks it."""
    broke = monkey.play(image, steps)
    if not broke:
        return None

    def same(shorter):
        again = monkey.play(image, shorter)
        return again is not None and again[0][:25] == broke[0][:25]

    short = monkey.shrink(steps[:broke[1]], same, 25)
    return f"{broke[0]}\nSave this in tests/monkey_found/ and fix it:\n{json.dumps(short)}"


def test_what_went_wrong_before(image):  # noqa: F811
    broke = {path.name: monkey.play(image, json.loads(path.read_text(encoding="utf-8"))) for path in FOUND}
    assert not any(broke.values()), broke


@pytest.mark.parametrize("seed", range(8))
def test_random_use(image, seed):  # noqa: F811
    assert not (broke := failure(image, monkey.make(seed, 50))), broke


def test_a_run_can_be_repeated_and_saved():
    steps = monkey.make(3, 60)
    assert steps == monkey.make(3, 60) == json.loads(json.dumps(steps)) and len(steps) == 60


def test_shrinking_leaves_only_what_matters():
    steps = [["wake"], ["steer", 1], ["plug"]] * 20 + [["turn", 1, 1]] + [["wake"]] * 7
    assert monkey.shrink(steps, lambda s: ["plug"] in s and ["turn", 1, 1] in s) == [["plug"], ["turn", 1, 1]]


@pytest.mark.parametrize("change,steps,what", [
    (("main/main.c", "0, 7, 8, 0, 0, 6,", "0, 7, 9, 0, 0, 6,"), [["wake"], ["hold", 0x900000, 12]], "the hat points at 9"),
    (("main/force.c", "slot > EFFECTS || !slots[slot].used)\n        return;\n    switch", "slot > 14u)\n        return;\n    switch"),
     [["report", monkey.set_effect(14).hex()]], "<= 13"),
    (("main/main.c", "if (length >= 2u && data[0] == COMMAND", "if (length == 2u && data[0] == COMMAND"), [], "gave up"),
], ids=["hat", "bad slot", "no way back"])
def test_the_monkey_notices_planted_bugs(tmp_path, monkeypatch, change, steps, what):
    from test_main_firmware import Board
    path = altered(tmp_path, monkeypatch, *change)
    monkeypatch.setattr(Board, "symbols", monkey.symbols(path.with_suffix(".elf")))
    broke = monkey.play(path.read_bytes(), steps)
    assert broke and what in broke[0]
