"""Our own motor program, compiled and run on the simulated chip. Never on a powered motor (docs/safety.md)."""
from pathlib import Path
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
import build as builder  # noqa: E402

from openvelocity.vwheel import motor_runs  # noqa: E402
from openvelocity.vwheel.motor_runs import TROUBLE, apart, constant, play, quick, settings, trouble  # noqa: E402
from openvelocity.vwheel.n32 import CALIBRATED  # noqa: E402
from openvelocity.vwheel.parts import add_sum  # noqa: E402


def compiled(out: Path) -> bytes:
    if not builder.find_tool("arm-none-eabi-gcc"):
        pytest.skip("needs arm-none-eabi-gcc")
    return builder.build("motor", out).read_bytes()


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    return compiled(tmp_path_factory.mktemp("motor"))


@pytest.fixture(scope="module")
def bench(program):
    return quick(program)


def check_force(b: motor_runs.Bench) -> None:
    """Both ways, stopped, and the angle and status it reports."""
    assert b.motor.aligned and not b.motor.faults and not b.world.missing and not b.world.misuse
    right, torque = b.motor.request, b.plant.torque
    # full force is 7600 units: half of a game's force, at full strength, in the first third of the soft start
    assert 0.08 < right < 0.34 and torque > 0
    assert b.plant.current == pytest.approx(right * 11.7, rel=0.05) and abs(b.plant.field) < 0.3
    assert b.motor.angle() == pytest.approx(b.plant.angle, abs=0.01)
    b.tell(constant(1, -5000))
    b.run(60)
    assert b.motor.request < -0.08 and b.plant.torque < 0
    b.tell(play(1, how=3))
    b.run(60)
    assert abs(b.motor.request) < 0.001 and abs(b.plant.current) < 0.1
    b.said = settings(strength=0)
    b.tell(constant(1, 10000), play(1))
    b.run(60)
    assert abs(b.motor.request) < 0.001


def test_force(bench):
    apart(check_force, bench)


@pytest.mark.parametrize("name", TROUBLE)
def test_trouble(bench, name):
    good, seen = apart(trouble, bench, name)
    assert good, seen


def test_the_first_start_saves_where_the_magnets_point(program):
    b = motor_runs.Bench(program, True, calibrated=False, hold=False)
    b.plant.angle = 0.3
    untouched = bytes(b.chip.flash[:0x6000])
    assert b.start(6000, soft=False) and not b.motor.faults and not b.world.misuse
    flash = b.chip.flash
    assert int.from_bytes(flash[0x4F000:0x4F004], "little") == CALIBRATED
    counts = int.from_bytes(flash[0x4F004:0x4F008], "little")
    off = (b.plant.pairs * counts / 16384 * 6.283185 + b.plant.offset + 3.141593) % 6.283185 - 3.141593
    assert abs(off) < 0.15                                        # rad, electrical: 1% of the force
    assert bytes(flash[:0x6000]) == untouched
    # Then the maker's app sets another center: 1 no force, 2 here it is. The chip starts again, and looks for the magnets anew
    b.said = None
    for step in (1, 2):
        b.motor.main.send(add_sum(b"\x45\x02" + bytes([step]) + bytes(13)))
        b.run(100)
        b.plant.speed = 0.0                                       # someone holds it still
    there = b.chip.sensor.angle()
    assert abs(int.from_bytes(flash[0x4E000:0x4E004], "little") - there) < 20 and len(b.chip.resets) == 2
    assert flash[0x4F000:0x4F008] == b"\xff" * 8 and bytes(flash[:0x6000]) == untouched


@pytest.mark.parametrize("name, file, right, wrong", [
    ("the supply drops to 11.5 V", "current.c", "#define LOWEST (12.0f", "#define LOWEST (11.0f"),
    ("the supply rises to 51 V", "current.c", "#define HIGHEST (45.0f", "#define HIGHEST (55.0f"),
    ("the sensor jumps", "current.c", "if (jumps >= 3u)", "if (jumps >= 30u)"),
    ("40 A is measured", "current.c", "#define MOST_CURRENT (36.0f", "#define MOST_CURRENT (50.0f"),
    ("the chip's comparators trip", "current.c", "fail(CUT_OFF);", ";"),
    ("the main chip goes silent", "force.c", "#define SILENT_MS 200u", "#define SILENT_MS 2000u"),
    (None, "current.c", "s32)sensor - start_angle", "s32)sensor + start_angle"),   # the force points the wrong way
    (None, "force.c", "(float)strength / 100.0f", "1.0f"),
])
def test_planted_mistakes_are_caught(tmp_path, monkeypatch, name, file, right, wrong):
    shutil.copytree(builder.HERE / "motor", tmp_path / "motor")
    shutil.copytree(builder.HERE / "common", tmp_path / "common")
    source = tmp_path / "motor" / file
    text = source.read_text(encoding="utf-8")
    assert text.count(right) == 1
    source.write_text(text.replace(right, wrong), encoding="utf-8")
    if file != "current.c":
        source = tmp_path / "motor/current.c"
    text = source.read_text(encoding="utf-8")
    source.write_text(text.replace("#define LEARN_ROUNDS 8192u", "#define LEARN_ROUNDS 512u"), encoding="utf-8")  # saves 0.4 s each
    monkeypatch.setattr(builder, "HERE", tmp_path)
    monkeypatch.setattr(builder, "FLOAT_FLAGS", [f for f in builder.FLOAT_FLAGS if f != "-Werror"])
    b = quick(compiled(tmp_path / "out"))
    if name:
        assert not trouble(b, name)[0]
    else:
        with pytest.raises(AssertionError):
            check_force(b)
