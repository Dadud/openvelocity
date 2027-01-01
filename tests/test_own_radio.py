"""Our own program for the radio chip, compiled and run on the simulated chip. Its radio registers are a model (A-55)."""
from dataclasses import replace
from pathlib import Path
import shutil
import sys

import pytest
from test_vwheel import lab  # noqa: F401
from test_vwheel_stock import owners_file, rim_file

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
import build as builder  # noqa: E402

from openvelocity.vwheel import radio_runs, scenarios, verdict  # noqa: E402
from openvelocity.vwheel.air import BB, Air  # noqa: E402
from openvelocity.vwheel.ch58 import RadioChip  # noqa: E402
from openvelocity.vwheel.parts import add_sum  # noqa: E402
from openvelocity.vwheel.radio_runs import Bench, words  # noqa: E402
from openvelocity.vwheel.world import MS, Unmodelled, World  # noqa: E402

PANEL = add_sum(bytes((0x80, 0x36, 1, 2, 3, 4, 5, 6)))


def compiled(out: Path) -> bytes:
    if not builder.find_tool(f"{builder.RISCV}-gcc"):
        pytest.skip("needs riscv64-unknown-elf-gcc")
    return builder.build_riscv("radio", out).read_bytes()


def copied(to: Path) -> None:
    for part in ("radio", "air"):
        shutil.copytree(builder.HERE / part, to / part)


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    return compiled(tmp_path_factory.mktemp("radio"))


def frames(bench: Bench, ms: int = 15) -> list[tuple[int, bytes]]:
    before = len(bench.out)
    bench.run(ms)
    return [(at, m) for at, port, m in bench.out[before:] if port == 1]


def check_basics(program: bytes) -> None:
    """Rim, pedals and panel in their places; lights back to the rim; the pace with and without a rim."""
    b = Bench(program, True)
    lib = b.chip.library
    number = 0x12345678                                       # the model's paired rim: 78 56 34 12
    assert lib.address == 0x71000000 | 0x34 << 15 | 0x56 << 7 | (0x78 + 0x12) // 2 and lib.channel == lib.address % 24
    assert int.from_bytes(b.chip.data_flash[:4], "little") == number
    for n in range(3):                                        # port 3 has to hear every message, not only the first
        b.tell(0, add_sum(b"\x23\x01\0\0" + words(n, 500, 1000)))
        pedals = b.out[-1][2][21:33]
        b.tell(3, add_sum(bytes((0x80, 0x36, n, 2, 3, 4, 5, 6))))
        assert pedals == add_sum(b"\x23\x01\0\0" + words(n, 500, 1000)) and b.out[-1][2][33:36] == bytes((0x80, 0x36, n))
    lights = add_sum(bytes((0x24, 0x0F, 0, 0, 9, 8, 7)).ljust(19, b"\0"), 1)
    said, answer = b.tell(1, lights)
    assert answer == lights and said[3] == [add_sum(bytes((3, 0x21, 9, 8, 7)))]
    with_rim = frames(b, 50)
    assert all(m[:15] == b.packet[:15] and m[43:45] == b"\x12\x02" and len(m) == 55 for _, m in with_rim)
    assert {round((y[0] - x[0]) / MS, 1) for x, y in zip(with_rim, with_rim[1:])} == {5.0}
    b.rim = False
    b.run(20)
    alone = frames(b, 60)
    assert {round((y[0] - x[0]) / MS, 1) for x, y in zip(alone, alone[1:])} <= {6.2, 6.3}
    b.run(1400)
    assert frames(b)[-1][1] == bytes(43) + b"\x12\x02" + bytes(10)     # everything fell silent
    assert not b.world.misuse and not b.world.missing and not b.chip.restarts


def test_basics(program):
    check_basics(program)


@pytest.mark.parametrize("file, right, wrong", [
    ("air/air.c", "address % 24u", "address % 23u"),             # listens on another channel
    ("radio/link.c", "air_start(rim, heard_buffer,", "air_start(rim, answer_buffer,"),
    ("radio/link.c", "if (what & SENT)\n        turn = 2;", ""),    # waits out the clock after each answer
    ("radio/main.c", "l->length = 0;\n        }\n    } else if (why == 2u)", "if (n != 3) l->length = 0;\n        }\n    } else if (why == 2u)"),  # stock's slip on port 3
    ("radio/main.c", "#define EVERY 10u", "#define EVERY 11u"),
    ("radio/main.c", "if (pedals_age++ >= FORGET)", "if (0)"),
])
def test_planted_mistakes_are_caught(tmp_path, monkeypatch, file, right, wrong):
    copied(tmp_path)
    source = tmp_path / file
    text = source.read_text(encoding="utf-8")
    assert right in text
    source.write_text(text.replace(right, wrong), encoding="utf-8")
    monkeypatch.setattr(builder, "HERE", tmp_path)
    monkeypatch.setattr(builder, "RISCV_FLAGS", [f for f in builder.RISCV_FLAGS if f != "-Werror"])
    if "turn = 2" in right:
        b = Bench(compiled(tmp_path / "out"), True)
        b.world.run(1000 * MS // 1000)
        for _ in range(40):                                   # it still works, only later: back on in over a tick, not at once
            if not b.chip.library.listening:
                break
            b.world.run(MS // 4)
        b.world.run(MS // 2)
        assert not b.chip.library.listening
    else:
        with pytest.raises(AssertionError):
            check_basics(compiled(tmp_path / "out"))


def test_a_damaged_rim_packet_changes_nothing(program):
    b = Bench(program, True)
    good = b.out[-1][2][:15]
    b.packet = b.packet[:4] + b"\xff" + b.packet[5:]          # the sum no longer fits
    assert all(m[:15] == good for _, m in frames(b, 40))


def test_noise_on_every_port_never_stops_it(program):
    b = Bench(program, True)
    for _ in range(25):
        for port in b.ports:
            port.send(b.world.rng.randbytes(b.world.rng.randrange(1, 120)))
        b.run(9)
    b.run(20)
    assert b.tell(3, PANEL)[0][1][-1][33:43] == PANEL
    assert not b.chip.restarts and not b.world.missing


def test_it_restarts_when_the_main_loop_stops(tmp_path, monkeypatch, program):
    """A main loop that never comes round clears no count. The same program without that line has to restart."""
    copied(tmp_path)
    source = tmp_path / "radio" / "main.c"
    text = source.read_text(encoding="utf-8")
    assert "    for (;;) {\n        watchdog();" in text
    source.write_text(text.replace("    for (;;) {\n        watchdog();", "    for (;;) {"), encoding="utf-8")
    monkeypatch.setattr(builder, "HERE", tmp_path)
    b = Bench(compiled(tmp_path / "out"), True)
    b.run(500)
    assert [why for _, why in b.chip.restarts] == ["watchdog"]
    assert frames(b)[-1][1][:15] == b.packet[:15]             # and comes back


@pytest.mark.parametrize("name", radio_runs.RUNS)
def test_on_the_whole_wheel(name, program, lab):  # noqa: F811
    result = scenarios.SCENARIOS[name](replace(lab, radio=program, stock=owners_file(), rim=rim_file()))
    if result.status == verdict.BLOCKED:
        pytest.skip(result.text)
    assert result.status == verdict.PASS, result


def test_the_model_refuses_what_nobody_described(program):
    chip = RadioChip(World(), program)
    chip.library = Air(chip)
    chip.power()
    with pytest.raises(Unmodelled):
        chip.write(0x4000C000 + BB + 4 * 7, 4, 1)
    assert chip.library.packet(bytes(16)) is None             # not set up, so it hears nothing
