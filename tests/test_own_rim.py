"""Our own program for the rim's chip, compiled and run on the simulated chip. Its radio registers are a model (A-55)."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys

import pytest
from test_vwheel import lab  # noqa: F401
from test_vwheel_stock import rim_file

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
import build as builder  # noqa: E402

from openvelocity.vwheel import rim_runs, scenarios, verdict  # noqa: E402
from openvelocity.vwheel.ch32 import MARK, PAD_LEFT, PAD_RIGHT  # noqa: E402
from openvelocity.vwheel.rim_runs import OFF, Bench, asks_for_loader, color  # noqa: E402

DARK, CALLING = bytes(3), bytes((150, 150, 0))


def compiled(name: str, out: Path) -> bytes:
    if not builder.find_tool(f"{builder.RISCV}-gcc"):
        pytest.skip("needs riscv64-unknown-elf-gcc")
    return builder.build_riscv(name, out).read_bytes()


@pytest.fixture(scope="module")
def programs(tmp_path_factory):
    out = tmp_path_factory.mktemp("rim")
    return {name: compiled(name, out) for name in ("rim", "radio")}


def message(buttons: int = 0, way: int = 0, direction: int = 8, paddles=(200, 200), dials=(0, 0)) -> bytes:
    body = bytes((0x24, 1, 2, 1)) + buttons.to_bytes(2, "little") + bytes((way << 4, direction))
    body += b"".join(p.to_bytes(2, "little") for p in paddles) + bytes(d & 255 for d in dials)
    return body + sum(body).to_bytes(2, "little")


def check_basics(program: bytes) -> None:
    """Against what docs/firmware/rim.md says of the messages, without stock's program."""
    b = Bench(program, True)
    assert b.says() == message()
    for bit in range(16):
        b.rim.press(f"{4 + bit // 8}.{bit % 8}")
        assert b.says(20) == message(1 << bit)
    for direction, held in enumerate((("up",), ("up", "right"), ("right",), ("right", "down"), ("down",), ("down", "left"), ("left",), ("left", "up"))):
        b.rim.press(*held)
        way = sum(1 << ("up", "right", "down", "left").index(name) for name in held)
        assert b.says(20) == message(0, way, direction)
    b.rim.press()
    b.chip.pads.update({PAD_LEFT: 4095, PAD_RIGHT: 50})
    assert b.says() == message(paddles=(10, 819))
    for dial, counts in ((0, 3), (1, -4), (0, -5)):               # back across where it started as well
        assert b.moved(dial, counts) == bytes((counts & 255, 0) if dial == 0 else (0, counts & 255))
    at = [t for t, _ in b.rim.sent[-40:]]
    assert round((at[-1] - at[0]) / 39 / 1_000_000) == 5000        # every 5 ms on average
    b.answer = color(10, 100, 200)
    assert b.shows() == [DARK] * 3 + [bytes((2, 20, 40)) if i in (7, 15) else bytes((10, 100, 200)) for i in range(3, 20)]
    b.base.rim = False
    b.run(1500)
    assert b.shows()[3] == bytes((10, 100, 200))
    b.run(400)
    seen = {bytes(b.shows(100)[3]) for _ in range(12)}
    assert seen == {DARK, CALLING}
    b.base.rim, b.answer = True, OFF
    assert b.shows(60)[3] == DARK
    assert not b.world.misuse and not b.world.missing and not b.chip.restarts


def test_basics(programs):
    check_basics(programs["rim"])


@pytest.mark.parametrize("file, right, wrong", [
    ("air/air.c", "#define MODE_SEND 0x5Au", "#define MODE_SEND 0xDAu"),      # the other chip's value
    ("air/air.c", "#define SPEED 0x3222D0u", "#define SPEED 0x3722D0u"),            # so is this
    ("rim/main.c", "{B, 13}, {B, 12}", "{B, 12}, {B, 13}"),
    ("rim/main.c", "6, 7, 8, 8, 5", "6, 5, 8, 8, 7"),                         # two diagonals
    ("rim/main.c", "word = g << 16 | r << 8 | b;", "word = r << 16 | g << 8 | b;"),
    ("rim/main.c", "i == 7u || i == 15u", "i == 7u"),
    ("rim/main.c", "left += readings[i];\n        right += readings[i + 1];", "right += readings[i];\n        left += readings[i + 1];"),
    ("rim/main.c", "#define DIAL 11u", "#define DIAL 1u"),
    ("rim/main.c", "#define GONE 350u", "#define GONE 250u"),
    ("rim/main.c", "#define SPEAK 8u", "#define SPEAK 9u"),
])
def test_planted_mistakes_are_caught(tmp_path, monkeypatch, file, right, wrong):
    bad = planted(tmp_path, monkeypatch, file, right, wrong)
    with pytest.raises(AssertionError):
        check_basics(bad)


def planted(tmp_path, monkeypatch, file, right, wrong) -> bytes:
    for part in ("rim", "air", "plug"):
        shutil.copytree(builder.HERE / part, tmp_path / part)
    source = tmp_path / file
    text = source.read_text(encoding="utf-8")
    assert right in text
    source.write_text(text.replace(right, wrong), encoding="utf-8")
    monkeypatch.setattr(builder, "HERE", tmp_path)
    monkeypatch.setattr(builder, "RISCV_FLAGS", [f for f in builder.RISCV_FLAGS if f != "-Werror"])
    return compiled("rim", tmp_path / "out")


def test_a_damaged_answer_changes_nothing(programs):
    b = Bench(programs["rim"], True)
    b.answer = color(1, 2, 3)
    assert b.shows()[3] == bytes((1, 2, 3))
    b.chip.library.damage, b.answer = (lambda answer: True), color(50, 60, 70)
    assert b.shows()[3] == bytes((1, 2, 3))


def test_it_restarts_when_the_main_loop_stops(tmp_path, monkeypatch):
    b = Bench(planted(tmp_path, monkeypatch, "rim/main.c", "        u32 now = ticks;\n\n        watchdog();", "        u32 now = ticks;\n"), True)
    assert [why for _, why in b.chip.restarts][0] == "watchdog"
    assert b.chip.mark_page and not b.world.misuse                # never reached by a computer: back to the loader


NO_USB = ("rim/usb.c", "EXTRAS = yes ? EXTRAS | 2u : EXTRAS & ~2u;", "(void)yes;")       # what 0.1.0 of the base did (EV-347)
SHORT = ("rim/main.c", "#define TRIAL_MS 60000u", "#define TRIAL_MS 1500u")


@pytest.mark.parametrize("file, right, wrong, plug, back", [(*NO_USB, True, True), (*SHORT, False, True), (*SHORT, True, False)])
def test_a_new_program_that_no_computer_reaches_goes_back_to_the_loader(tmp_path, monkeypatch, file, right, wrong, plug, back):
    source = planted(tmp_path, monkeypatch, file, right, wrong)
    if file != SHORT[0]:
        path = tmp_path / SHORT[0]
        path.write_text(path.read_text(encoding="utf-8").replace(*SHORT[1:]), encoding="utf-8")
        source = compiled("rim", tmp_path / "out")
    b = Bench(source, True, plug=plug)
    b.run(1500)
    assert (b.chip.mark_page is not None) == back and not b.world.misuse
    if not back:                                                  # reached once: it stays, also without a computer
        b.computer.plugged = False
        b.chip.power(False)
        b.chip.power()
        b.run(2000)
        assert b.chip.mark_page is None and b.says() == message()


def test_a_computer_can_ask_for_the_loader(programs):
    page, restarts, _ = asks_for_loader(programs["rim"], True)
    assert page == MARK.to_bytes(4, "little") + bytes(252) and restarts == 1


@pytest.mark.parametrize("base, late, marked", [(False, False, True), (True, False, False), (False, True, False)])
def test_select_held_from_the_start_asks_for_the_loader(tmp_path, monkeypatch, base, late, marked):
    """Only without a base, and only from the start. Held for 0.5 s here instead of 5, to save time."""
    b = Bench(planted(tmp_path, monkeypatch, "rim/main.c", "#define HOLD 1333u", "#define HOLD 133u"), True)
    b.base.rim = base
    b.rim.press("4.7")
    if not late:
        b.chip.power()
    b.run(1950)
    assert (b.chip.mark_page is not None) == marked


@pytest.mark.parametrize("name", rim_runs.RUNS)
def test_on_the_whole_wheel(name, programs, lab):  # noqa: F811
    result = scenarios.SCENARIOS[name](replace(lab, radio=programs["radio"], own_rim=programs["rim"], rim=rim_file()))
    if result.status == verdict.BLOCKED:
        pytest.skip(result.text)
    assert result.status == verdict.PASS, result
