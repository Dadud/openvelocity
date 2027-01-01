"""The parts of the chip only the stock programs use, and stock itself when the owner's file is here."""
from pathlib import Path

import pytest
from test_vwheel import chip, lab  # noqa: F401

from openvelocity.config import resolve_archive
from openvelocity.installer import Seen
from openvelocity.thumb_sim import asm
from openvelocity.updater_sim import MAIN
from openvelocity.vwheel import clone, drives, i2c, install, scenarios, sound, verdict
from openvelocity.vwheel.f103 import APP, Chip
from openvelocity.vwheel.usb import controls
from openvelocity.vwheel.world import MS, US, World

RCC, I2C, RTC, DMA2, UART4 = 0x40021000, i2c.I2C1, 0x40002800, 0x40020400, 0x40004C00


def powered(**options) -> Chip:
    c = chip(**options)
    for at, value in ((0x14, 0x17), (0x18, 0x7FFF), (0x1C, 0x1FFFFFFF)):   # every clock on
        c.store(RCC + at, 4, value)
    return c


def open_extras(c: Chip) -> None:
    c.store(clone.GATE, 4, 1)
    for key in clone.KEYS:
        c.store(clone.LOCK, 4, key)
    c.store(clone.QSPI, 4, clone.QSPI_KEY)


@pytest.mark.parametrize("kind", clone.KINDS)
def test_the_rom_clock_call_works_only_when_unlocked(kind):
    c = powered(clone=kind)
    c.store(RCC, 4, 0x01010001)
    c.world.run(5 * MS)
    c.cpu.r[0] = 0x10280000 if kind != 28 else 1
    c.extras.rom_call()
    assert c.world.misuse and not c.cfgr >> 28          # locked: nothing happened
    c.world.misuse.clear()
    open_extras(c)
    if kind == 28:                                      # this kind sets the multiplier itself
        c.store(RCC + 4, 4, 0x10280000)
    c.extras.rom_call()
    c.store(RCC + 4, 4, c.cfgr | 1 << 16)
    c.store(RCC + 4, 4, c.cfgr | 2)
    assert c.hz == 27 * 8_000_000 and not c.world.misuse


def test_an_st_chip_has_none_of_it():
    c = powered()
    with pytest.raises(Exception, match="read of 0x1ffff7e8"):
        c.load(clone.KIND, 4)


@pytest.mark.parametrize("lsi", [30_000, 40_000, 60_000])
def test_the_slow_counter_follows_the_slow_clock(lsi):
    c = powered(lsi=lsi)
    c.store(RTC + 0xC, 4, 3)
    assert c.world.misuse and c.rtc.divider == 0x7FFF   # protected until the power block says otherwise
    c.store(0x40007000, 4, 1 << 8)
    c.store(0x40021020, 4, 0x8200)
    c.store(RTC + 0xC, 4, 3)
    c.store(RTC + 0x18, 4, 1)
    c.store(RTC + 0x1C, 4, 0xFFFE)
    c.world.run(100 * MS)
    now = c.load(RTC + 0x18, 4) << 16 | c.load(RTC + 0x1C, 4)
    assert abs(now - 0x1FFFE - lsi / 4 / 10) <= 1       # crosses the 16 bit half on the way
    before = c.rtc.now()
    c.reset("software", 1 << 28)
    assert c.rtc.now() >= before                        # a restart doesn't stop it, losing power does
    c.power(False)
    c.power()
    assert c.rtc.now() == 0


def i2c_send(c: Chip, address: int, data: bytes) -> bool:
    """One message, the way a polling program does it. False: nobody answered."""
    def wait(flag: int) -> None:
        for _ in range(200):
            if c.load(I2C + 0x14, 4) & (flag | i2c.NO_ANSWER):
                return
            c.world.run(5 * US)
        raise AssertionError("the flag never came")
    c.store(I2C, 4, 1 | i2c.START)
    wait(i2c.SB)
    c.store(I2C + 0x10, 4, address)
    wait(i2c.ADDR)
    answered = bool(c.load(I2C + 0x14, 4) & i2c.ADDR)
    c.load(I2C + 0x18, 4)
    for byte in data if answered else b"":
        c.store(I2C + 0x10, 4, byte)
        wait(i2c.BTF)
    return answered


def test_i2c_takes_its_time_and_notices_who_is_missing():
    c = powered(world=World(strict=False))
    phones = c.i2c.parts[i2c.HEADPHONES] = i2c.Headphones()
    c.store(I2C + 0x1C, 4, 0x8000 | 60)                 # 8 MHz / (3 * 60): 44 kHz
    start = c.world.now
    assert i2c_send(c, i2c.HEADPHONES, bytes([6 << 1 | 1, 0x0D]))
    assert c.world.now - start >= 3 * 9 * 180 * 125_000
    c.store(I2C, 4, 1 | i2c.STOP)
    assert phones.settings == {6: 0x10D}
    assert i2c_send(c, i2c.HEADPHONES, bytes([6 << 1]))  # choose it, then read it back
    c.store(I2C, 4, 1 | i2c.START)
    c.store(I2C + 0x10, 4, i2c.HEADPHONES | 1)
    c.world.run(1 * MS)
    c.load(I2C + 0x18, 4)
    got = []
    for _ in range(2):
        c.world.run(1 * MS)
        assert c.load(I2C + 0x14, 4) & i2c.RXNE
        got.append(c.load(I2C + 0x10, 4))
    assert got == [1, 0x0D]
    assert not i2c_send(c, i2c.AUTHENTICATION, b"")
    assert c.world.missing == {"test: no answer from I2C part 0x40": 1}


def test_the_console_chip_only_says_it_is_there():
    part = i2c.ConsoleChip()
    assert part.read() == b""
    part.write(b"\x80" + i2c.HELLO + b"\x12\x34")
    part.write(b"\x80")
    assert part.read()[4] == 0x85 and not any(part.read()[9:])
    part.write(b"\x80" + bytes([3, 0, 6, 0, 0x99, 0, 2, 0, 20]) + b"\x12\x34")   # any real question
    assert part.read() == b""


def test_a_serial_port_on_the_second_dma_waits_until_the_port_asks():
    c = powered()
    c.store(0x40011000 + 4, 4, 0x44444B44)              # PC10
    c.store(UART4 + 8, 4, 69)
    c.store(UART4 + 0xC, 4, 1 << 13 | 1 << 3)
    c.ram[:4] = b"wait"
    heard = []
    c.usarts[UART4].sinks.append(lambda byte, baud, when: heard.append(byte))
    for at, value in ((0x5C, 4), (0x60, UART4 + 4), (0x64, 0x20000000), (0x58, 0x91)):   # channel 5
        c.store(DMA2 + at, 4, value)
    c.world.run(2 * MS)
    assert not heard and c.load(DMA2 + 0x5C, 4) == 4
    c.store(UART4 + 0x14, 4, 1 << 7)
    c.world.run(2 * MS)
    assert bytes(heard) == b"wait" and c.load(DMA2, 4) >> 16 & 2
    c.store(DMA2 + 4, 4, 0xF0000)
    assert c.load(DMA2, 4) == 0


def test_sound_keeps_the_headphone_chips_pace():
    c = powered()
    going = []
    c.sound.pace = lambda: bool(going)
    for at, value in ((0x20, 192), (0x24, sound.SPI3 + 0xC), (0x28, 0x20000000)):
        c.store(DMA2 + at, 4, value)
    c.store(sound.SPI3 + 4, 4, 2)
    c.store(DMA2 + 0x1C, 4, 0x35B7)
    c.store(sound.SPI3 + 0x1C, 4, 0xC10)
    c.world.run(3 * MS)
    assert c.load(DMA2, 4) == 0                         # no clock, no progress
    going.append(1)
    c.store(sound.SPI3 + 0x1C, 4, 0xC10)
    c.world.run(1100 * US)                              # 96 samples, both ears: 1 ms
    assert c.load(DMA2, 4) >> 4 & 15 == 5
    c.world.run(1 * MS)
    assert c.load(DMA2, 4) >> 4 & 15 == 7




@pytest.mark.parametrize("idle", [False, True])
def test_only_a_loop_that_changes_nothing_is_skipped(idle):
    """The first loop writes a new number to memory each time round, the second only looks."""
    body = asm(0x4B03, 0x6818, 0x4288, 0xD0FC, 0xBE00) if idle else asm(0x4B03, 0x6818, 0x3001, 0x6018, 0xE7FB)
    image = (0x20001000).to_bytes(4, "little") + (APP + 9).to_bytes(4, "little") + body
    image = image.ljust(24, b"\0") + (0x20000040).to_bytes(4, "little") * 2
    steps, seen = [], []
    for skip in (False, True):
        c = Chip(World(), "test", image, dirty=False)
        c.power()
        c.ram[0x40:0x44] = c.cpu.r[1].to_bytes(4, "little") if idle else bytes(4)
        c.skip = skip
        for _ in range(100):
            c.world.run(20 * US)
        steps.append(c.cpu.steps)
        seen.append(int.from_bytes(c.ram[0x40:0x44], "little"))
    assert steps[1] < steps[0] / 5 if idle else steps[0] == steps[1], steps
    assert seen[0] == seen[1] and (idle or seen[0] > 1000)


def test_a_computer_finds_the_controls_among_other_parts():
    sound_part, hid = bytes([9, 4, 0, 0, 1, 1, 1, 0, 0, 7, 5, 0x81, 1, 4, 0, 1]), bytes(
        [9, 4, 3, 0, 2, 3, 0, 0, 0, 9, 0x21, 0x11, 1, 0, 1, 0x22, 0xC3, 5, 7, 5, 0x82, 3, 64, 0, 1, 7, 5, 4, 3, 64, 0, 1])
    assert controls(bytes([9, 2, 0, 0, 2, 1, 0, 0xA0, 50]) + sound_part + hid) == [{"number": 3, "size": 1475, "in": 2, "out": 4}]


def owners_file() -> bytes | None:
    try:
        return (Path(resolve_archive()) / "firmware" / "VelocityOneTuner_Firmware.bin").read_bytes()
    except (OSError, SystemExit, TypeError):
        return None


def private_file(name: str) -> bytes | None:
    try:
        return next(Path(resolve_archive()).rglob(name)).read_bytes()
    except (OSError, SystemExit, TypeError, StopIteration):
        return None


def rim_file() -> bytes | None:
    return private_file("VelocityOneTuner_Wheel_Firmware.bin")


@pytest.mark.parametrize("name", scenarios.stock_runs.RUNS)
def test_stock(lab, name):  # noqa: F811
    """Slow: a few minutes each."""
    lab.stock, lab.rim = owners_file(), rim_file()
    if not lab.stock:
        assert scenarios.SCENARIOS[name](lab).status == verdict.BLOCKED
        pytest.skip("no private stock firmware configured")
    result = scenarios.SCENARIOS[name](lab)
    assert result.status == verdict.PASS, result


@pytest.mark.parametrize("cut", [False, True])
def test_the_install_tool_on_a_wheel_that_runs_stock(lab, tmp_path, cut):  # noqa: F811
    """Stock itself goes into update mode when asked, and comes back whole."""
    lab.stock = owners_file()
    if not lab.stock:
        pytest.skip("no private stock firmware configured")
    w, link, tool = install.play(lab, tmp_path, cut=cut, say=lambda text: None)
    assert tool.backup.exists()                         # ours did run: its settings were saved
    assert link.look() == Seen("running", "stock", "1.92") and not tool.path.exists()
    assert w.main.flash[0x10000:].startswith(tool.stock.part(MAIN)) and not w.loader.refused
    assert not w.world.misuse["main: flash write the chip would refuse"]


@pytest.mark.parametrize("name", ["crash", "game-stops"])
def test_ours_drives_like_stock(lab, name):  # noqa: F811
    lab.stock = owners_file()
    if not lab.stock:
        pytest.skip("no private stock firmware configured")
    what = drives.DRIVES[name]
    stock = drives.drive(scenarios.stock_runs.with_stock(lab), what, None)
    ours = drives.drive(scenarios.stock_runs.on_stocks_chip(lab), what, drives.STOCKS)
    assert stock.measured["torque RMS, Nm"] > 1
    assert ours.measured["torque RMS, Nm"] == pytest.approx(stock.measured["torque RMS, Nm"], rel=0.02)
    for a, b in zip(stock.rows[::10], ours.rows[::10]):
        assert a[2] == pytest.approx(b[2], abs=3) or a[1] != stock.rows[max(0, round(a[0] * 500) - 10)][1], a
