"""The simulated radio chip without the stock program, which `test_vwheel_stock` runs."""
from __future__ import annotations

import pytest

from openvelocity.vwheel.ch58 import BACK, DATA_FLASH, FLASH, RAM, TICK, RadioChip
from openvelocity.vwheel.world import MS, US, Unmodelled, World

PORT, CONTROL = 0x40003400, 0xE000E000


def chip(*code: int) -> RadioChip:
    """Runs `code` (half words) and then waits for ever."""
    program = b"".join(h.to_bytes(2, "little") for h in (*code, 0xA001)).ljust(0x2000, b"\0")
    c = RadioChip(World(), program)
    c.power()
    return c


def port(c: RadioChip, level: int = 3) -> None:
    """Port 1 as the stock program sets it up: 80 MHz, divisor 11."""
    c.write(0x40001008, 2, 0x46)
    c.write(PORT + 0xC, 2, 11)
    c.write(PORT + 0xE, 1, 1)
    c.write(PORT + 2, 1, level << 6 | 7)
    c.write(PORT + 1, 1, 0x41)
    c.write(PORT, 1, 8)


def test_a_byte_takes_its_time_and_the_queue_holds_eight():
    c, seen = chip(), []
    port(c)
    assert c.hz == 80_000_000 and c.uarts[1].baud == 909_090
    c.uarts[1].sinks.append(lambda byte, baud, when: seen.append((byte, when)))
    for byte in range(9):
        c.write(PORT + 8, 1, byte)             # one goes out at once, eight wait
    assert not c.world.misuse and c.read(PORT + 0xB, 1) == 8
    c.write(PORT + 8, 1, 9)
    assert c.world.misuse
    c.world.run(MS)
    assert [b for b, _ in seen] == list(range(9))
    assert seen[-1][1] - seen[0][1] == pytest.approx(8 * 11 * US, rel=0.001)


def test_it_interrupts_at_the_level_and_after_a_pause():
    c = chip()
    port(c)
    u = c.uarts[1]
    for i in range(6):
        u.receive(i, 921_600, 0)
    assert 27 not in c.pending and c.read(PORT + 4, 1) == 1
    u.receive(6, 921_600, 0)
    assert 27 in c.pending and c.read(PORT + 4, 1) == 4
    assert [c.read(PORT + 8, 1) for _ in range(6)] == list(range(6)) and 27 not in c.pending
    c.world.run(100 * US)
    assert 27 in c.pending and c.read(PORT + 4, 1) == 0xC
    assert c.read(PORT + 8, 1) == 6 and 27 not in c.pending
    for i in range(9):
        u.receive(i, 921_600, 0)
    assert len(u.got) == 8 and any("lost a byte" in what for what in c.world.misuse)


def test_an_interrupt_keeps_what_the_chip_keeps():
    c = chip()
    table, handler = 0x1100, 0x1200
    c.flash = c.flash[:table - FLASH] + b"".join(handler.to_bytes(4, "little") for _ in range(64)) + c.flash[table - FLASH + 256:]
    at = handler - FLASH                      # c.li a0, 5; c.li s0, 6; mret
    c.flash = c.flash[:at] + bytes.fromhex("1545" "1944" "73002030") + c.flash[at + 8:]
    c.csrs[0x305], c.csrs[0x300], c.enabled = table | 3, 8, 1 << 27
    c.x[8], c.x[10] = 1, 2
    c.pending.add(27)
    c._interrupt()
    assert c.pc == handler
    while c.active:
        c.pending.clear()
        c.step()
    assert (c.pc, c.x[10], c.x[8]) == (FLASH, 2, 6)     # s0 is the handler's own to save


def test_tasks_events_and_timers():
    c = chip()
    c.write(0x40001008, 2, 0x46)
    lib, seen = c.library, []
    # Each task is the same two instructions: hand back bit 1 of its events as not done (c.andi a0...; ret)
    at = 0x1400 - FLASH                       # andi a0, a1, 2; ret
    c.flash = c.flash[:at] + bytes.fromhex("13f52500" "8280") + c.flash[at + 6:]
    assert lib.register(0x1400) == 0 and lib.register(0x1400) == 1
    loop = lib.calls[0x20001484]

    def watched(*args):
        before = list(lib.events)
        loop(*args)
        if any(before):
            seen.append((before, c.world.time))
    lib.calls[0x20001484] = watched
    c.pc = 0x20001484
    c.x[1] = 0x20001484
    lib.set_event(1, 1)
    lib.start_timer(0, 4, 8)
    c.world.run(20 * MS)
    assert [e for e, _ in seen] == [[0, 1], [4, 0]] and seen[1][1] == pytest.approx(8 * TICK, abs=5 * US)
    lib.set_event(0, 2)                       # not done, so it is asked again
    c.world.run(50 * US)
    assert len(seen) > 4 and lib.events[0] | 2 == 2


def test_the_rims_packet_reaches_the_callback_and_the_answer_goes_back():
    c = chip()
    lib = c.library
    at = 0x1400 - FLASH                       # the callback only returns
    c.flash = c.flash[:at] + bytes.fromhex("8280") + c.flash[at + 2:]
    c.csrs[0x300] = 8
    config = RAM + 0x100
    c.write(config + 16, 4, 0x1400)
    lib.radio_set(config)
    assert lib.packet(b"abc") is None          # not listening yet
    c.ram[0x200:0x203] = b"xyz"
    lib.radio_receive(RAM + 0x200, 3)
    told = []
    tell = lib.tell
    lib.tell = lambda what, packet: (told.append((what, packet)), tell(what, packet))
    assert lib.packet(b"abc") == b"xyz" and lib.packet(b"abc") is None
    c.world.run(MS)
    assert told == [(3, b"\xc4\x03abc"), (4, b"")] and not c.active and c.pc == FLASH


def test_saved_data_and_unknown_hardware():
    c = chip()
    buffer = RAM + 0x40
    c.write(buffer, 4, 0x11223344)
    c.library.flash(2, DATA_FLASH, buffer, 4)
    assert c.read(DATA_FLASH, 4) == 0x12345678 & 0x11223344
    c.library.flash(1, DATA_FLASH, 0, 256)
    c.library.flash(2, DATA_FLASH, buffer, 4)
    assert c.read(DATA_FLASH, 4) == 0x11223344
    for action in (lambda: c.read(0x4000C268, 4), lambda: c.write(0x4000C268, 4, 1), lambda: c.library.flash(9, 0, 0, 0)):
        with pytest.raises(Unmodelled):
            action()
    with pytest.raises(Exception, match="runs at"):
        c.fetch(BACK - 2)
