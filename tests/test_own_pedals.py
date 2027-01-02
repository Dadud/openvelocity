"""Our own program for the pedals' chip, compiled and run on the simulated chip."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys

import pytest
from test_vwheel import lab  # noqa: F401
from test_vwheel_stock import private_file

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
import build as builder  # noqa: E402

from openvelocity.vwheel import pedals_runs, scenarios, verdict  # noqa: E402
from openvelocity.vwheel.parts import add_sum  # noqa: E402
from openvelocity.vwheel.pedals import MARK, SAVED, PedalsChip  # noqa: E402
from openvelocity.vwheel.pedals_runs import REST, Bench, asks_for_loader  # noqa: E402
from openvelocity.vwheel.world import US, World  # noqa: E402

PAGE = SAVED - 0x08000000


def compiled(out: Path) -> bytes:
    if not builder.find_tool("arm-none-eabi-gcc"):
        pytest.skip("needs arm-none-eabi-gcc")
    return builder.build("pedals", out).read_bytes()


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    return compiled(tmp_path_factory.mktemp("pedals"))


def expected(number: int, x: int, dead: int = 0, shape: int = 1) -> int:
    """What docs/firmware/pedals.md says comes out, for a pedal that started at REST and was never pressed further than its guessed range."""
    low, high = REST[number], REST[number] + (1280 if number == 1 else 2560)
    top = high - 100
    low += (top - low) * dead // 100 + 200
    middle = low + (top - low) * 2 // 3
    at = (0 if x <= low else 1024 if x >= top else (x - low) * 341 // (middle - low) if x < middle
          else 341 + (x - middle) * 683 // (top - middle))
    if shape == 1:
        return min(65535, at * 64)
    return round((min(at, 1023) / 1023) ** (2.5 if shape == 0 else 0.2 if number == 1 else 0.45) * 65535)


def check_basics(program: bytes) -> None:
    b = Bench(program)
    assert b.says() == b.shows() == (0, 0, 0)
    for levels in ((501, 701, 901), (1000, 900, 2000), (2300, 1400, 1300), (2759, 1679, 3159)):
        assert b.says(*levels) == b.shows() == tuple(expected(i, x) for i, x in enumerate(levels))
    at = [t for t, _ in b.heard[-30:]]
    assert round((at[-1] - at[0]) / 29 / 1_000_000) == 4000
    b.tell((10, 20, 30), (0, 2, 2), usb=False)
    levels = (1500, 1200, 2000)
    for i, (got, want) in enumerate(zip(b.says(*levels), (expected(i, x, (10, 20, 30)[i], (0, 2, 2)[i]) for i, x in enumerate(levels)))):
        assert abs(got - want) <= 1, (i, got, want)
    assert b.chip.flash[PAGE:PAGE + 16] == bytes.fromhex("ff11ff11 1e0014000a00 020002000000")
    assert b.says(4000, 4000, 4000) == (65535, 65535, 65535)
    assert b.clean and [why for _, why in b.chip.resets] == ["power"]


def test_basics(program):
    check_basics(program)


@pytest.mark.parametrize("right, wrong", [
    ("readings + PEDALS - 1u - i", "readings + i"),                         # the wrong way around
    ("i == 1u ? 1280u : 2560u", "2560u"),
    ("* dead[i] / 100", "* dead[i] / 128"),
    ("low += 200;", "low += 100;"),
    ("* 341 /", "* 340 /"),
    ("i == 1u ? curve_brake", "i == 2u ? curve_brake"),
    ("put(tx + 10, sum(tx, 10));", "put(tx + 10, sum(tx, 9));"),
    ("#define SPEAK 4u", "#define SPEAK 5u"),
    ("2u << 14; /* the converter", "0u << 14; /* the converter"),             # faster than the converter can go
    ("dead[PEDALS - 1u - i] = ", "dead[i] = "),
])
def test_planted_mistakes_are_caught(tmp_path, monkeypatch, right, wrong):
    bad = planted(tmp_path, monkeypatch, right, wrong)
    with pytest.raises(AssertionError):
        check_basics(bad)


def planted(tmp_path, monkeypatch, right, wrong, **also) -> bytes:
    for part in ("pedals", "plug", "common"):
        shutil.copytree(builder.HERE / part, tmp_path / part)
    source = tmp_path / "pedals/main.c"
    text = source.read_text(encoding="utf-8")
    assert right in text
    text = text.replace(right, wrong)
    if also:
        text = text.replace("#define TRIAL_MS 60000u", "#define TRIAL_MS 1500u")
    source.write_text(text, encoding="utf-8")
    monkeypatch.setattr(builder, "HERE", tmp_path)
    monkeypatch.setattr(builder, "FLAGS", [f for f in builder.FLAGS if f != "-Werror"])
    return compiled(tmp_path / "out")


def test_small_changes_at_rest_are_ignored(program):
    b = Bench(program)
    b.says(1500, 1000, 1900)
    b.run(450)
    before = b.says()
    assert b.says(1515, 1015, 1915) == before
    assert b.says(1530, 1030, 1930) != before
    after = b.says()
    assert b.says(1540, 1040, 1940) != after                       # for a while after a real change, every one counts


def test_settings_last_and_nonsense_is_bounded(program):
    b = Bench(program)
    b.tell((255, 100, 7), (9, 3, 0), usb=True)
    assert b.chip.flash[PAGE + 4:PAGE + 16] == bytes.fromhex("07005a005a00 000001000100")
    assert b.asks(0x81, 0xE0)[:9] == bytes((0x64, 0x81, 0xE0, 7, 90, 90, 0, 1, 1))
    assert b.asks(0x81, 0x01)[:5] == bytes((0x64, 0x81, 1, 4, 1))
    b.chip.press(*REST)
    b.chip.power(False)
    b.chip.power()
    b.run(400)
    assert b.asks(0x81, 0xE0)[3:9] == bytes((7, 90, 90, 0, 1, 1))
    good = add_sum(bytes((0x23, 1, 2, 2, 1, 1, 1, 1, 1, 1)))
    b.base.send(good[:-2] + bytes((good[10] ^ 1, good[11])))
    b.run(50)
    assert b.asks(0x81, 0xE0)[3:9] == bytes((7, 90, 90, 0, 1, 1))
    assert b.clean


@pytest.mark.parametrize("usb", [True, False])
def test_it_hands_over_to_the_loader_and_leaves_it_alone(program, usb):
    b = Bench(program, loader=bytes(range(256)) * 96)
    page, restarts = asks_for_loader(b, usb)
    assert page == b"\1\0\0\0".ljust(0x800, b"\xff") and restarts == 1 and b.chip.state == "loader"
    assert b.chip.flash[:0x6000] == bytes(range(256)) * 96


@pytest.mark.parametrize("at", [0x400, 0x2000, -5])
def test_a_damaged_program_asks_for_the_loader(program, at):
    bad = bytearray(program)
    bad[at] ^= 0x10
    b = Bench(bytes(bad), start=False)
    b.chip.power()
    b.run(200)
    assert b.chip.word(MARK) == 1 and b.chip.state == "loader"


def test_a_message_the_size_of_the_buffer_does_no_harm(program):
    b = Bench(program)
    b.base.send(bytes(range(256)) * 3)
    b.run(60)
    assert b.says(1500, 1000, 1900) == tuple(expected(i, x) for i, x in enumerate((1500, 1000, 1900))) and b.clean


def test_it_restarts_when_the_main_loop_stops(tmp_path, monkeypatch):
    right = "        WATCHDOG_KICK();\n        trial(0);"
    b = Bench(planted(tmp_path, monkeypatch, right, "        trial(0);"))
    b.run(2500)
    assert "watchdog" in [why for _, why in b.chip.resets]


def test_the_converter_has_to_be_set_up_right():
    """The model refuses what it doesn't know instead of giving readings."""
    from openvelocity.vwheel.f103 import ADC
    from openvelocity.vwheel.world import Unmodelled
    chip = PedalsChip(World(0, 20 * US), bytes(64))
    chip.power()
    chip.regs[ADC + 8] = 1 | 1 << 22
    with pytest.raises(Unmodelled):
        chip._convert()


@pytest.mark.parametrize("name", pedals_runs.RUNS)
def test_on_the_whole_wheel(name, program, lab, tmp_path):  # noqa: F811
    radio = builder.build_riscv("radio", tmp_path).read_bytes() if builder.find_tool(f"{builder.RISCV}-gcc") else None
    result = scenarios.SCENARIOS[name](replace(lab, radio=radio, own_pedals=program, pedals=private_file("VelocityOneTuner_Pedals_Firmware.bin")))
    if result.status == verdict.BLOCKED:
        pytest.skip(result.text)
    assert result.status == verdict.PASS, result


TRIAL = 0x0802F800


@pytest.mark.parametrize("right, wrong", [
    ("USB_PULL_UP = yes ? 1u : 0u;", "(void)yes;"),                                            # what 0.1.0 of the base did (EV-347)
    ("        tell_computer();\n", "        tell_computer();\n        if (ms == 50u)\n            for (;;)\n                ;\n"),
    ("    settings_load();\n    inputs_init();", "    settings_load();\n    restart(); /* all that the fault handler does */"),
])
def test_a_new_program_that_no_computer_can_reach_goes_back_to_the_loader(tmp_path, monkeypatch, right, wrong):
    """Without this, a mistake like 0.1.0's would leave pedals that can only be rescued by opening them."""
    b = Bench(planted(tmp_path, monkeypatch, right, wrong, short_trial=True), start=False)
    b.chip.power()
    assert b.until(lambda: b.chip.state == "loader", 4_000)
    assert b.chip.word(MARK) == 1


def test_a_program_that_was_reached_once_stays(tmp_path, monkeypatch):
    b = Bench(planted(tmp_path, monkeypatch, "#define SPEAK 4u", "#define SPEAK 4u", short_trial=True))
    assert b.chip.word(TRIAL) == 0                                 # started, and reached
    b.computer.plugged = False
    b.chip.power(False)
    b.chip.power()
    b.run(2_500)
    assert b.chip.state == "app" and b.chip.word(MARK) == 0xFFFFFFFF and b.clean
