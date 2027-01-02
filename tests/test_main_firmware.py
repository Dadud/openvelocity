"""Our own main-chip firmware on a simulated board, talking to a simulated computer."""
from pathlib import Path
import random
import subprocess
import sys

import pytest

from openvelocity.config import resolve_archive
from openvelocity.thumb_sim import SimError, ThumbSim

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
from build import build, find_tool  # noqa: E402

BASE, SAVED = 0x08010000, 0x08039000
GPIOA, GPIOB, GPIOC, TIM2 = 0x40010800, 0x40010C00, 0x40011000, 0x40000000
RCC, SYSTICK, AIRCR, IWDG, BKP = 0x40021000, 0xE000E010, 0xE000ED0C, 0x40003000, 0x40006C04
ADC, FLASH, USB, PMA = 0x40012400, 0x40022000, 0x40005C00, 0x40006000
USART1, USART2, USART3 = 0x40013800, 0x40004400, 0x40004800
MOTOR_RX, MOTOR_TX, RADIO_RX, DISPLAY_RX, DISPLAY_TX = 5, 4, 3, 6, 7
LOG = (0x0803E000, 0x0803E800)  # flash pages for our own settings
PRESSED = {"VIEW": ("C", 4), "MENU": ("B", 0), "SHARE": ("C", 5), "GUIDE": ("A", 7),
           "POWER": ("A", 0), "SPARE": ("A", 1)}


class Restarted(Exception):
    pass


class PowerCut(Exception):
    pass


@pytest.fixture(scope="module")
def image(tmp_path_factory):
    if not find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    path = build("main", tmp_path_factory.mktemp("main"))
    names = subprocess.run([find_tool("arm-none-eabi-nm"), str(path.with_suffix(".elf"))],
                           capture_output=True, text=True, check=True).stdout
    Board.symbols = {line.split()[2]: int(line.split()[0], 16) for line in names.splitlines()}
    return path.read_bytes()


def with_sum(body: bytes, size: int = 2) -> bytes:
    return body + (sum(body) & (1 << 8 * size) - 1).to_bytes(size, "little")


def motor_status(position=0, flags=0x20, panel=bytes(5), pedals=(0, 0, 0), accessory=bytes(8), types=0) -> bytes:
    body = (b"\x25\x01" + bytes([flags, 0]) + position.to_bytes(4, "little", signed=True) + panel
            + bytes([types]) + b"".join(p.to_bytes(2, "little") for p in pedals) + accessory)
    return with_sum(body)


def rim_block(buttons=bytes(3), dials=(0, 0), paddles=(1000, 1000)) -> bytes:
    body = b"\x24\x01\0\0" + buttons + b"\0" + b"".join(p.to_bytes(2, "little") for p in paddles)
    body += bytes(d & 0xFF for d in dials)
    return with_sum(body, 1) + bytes(6)


def pedal_block(throttle=0, brake=0, clutch=0) -> bytes:
    return with_sum(b"\x23\x01\0\0" + b"".join(p.to_bytes(2, "little") for p in (throttle, brake, clutch)))


def panel_block(body=bytes(6)) -> bytes:
    return with_sum(b"\x80\x36" + body)


def radio_frame(rim=bytes(21), pedals=bytes(12), panel=bytes(10), accessories=bytes(8), types=b"\0\0") -> bytes:
    frame = rim + pedals + panel + b"\0\0" + accessories + types
    assert len(frame) == 55
    return frame


class Board:
    """Clocks, pins, serial DMA, flash, and the USB block seen from the computer's side."""

    symbols: dict[str, int] = {}

    def __init__(self, image: bytes, *, crystal=True, watchdog=True, starts=0, power=0, held=(), saved=None, log=None):
        self.crystal, self.starts, self.held, self.power = crystal, starts, set(held), power
        self.us = self.reads = self.ticks = self.kicks = 0
        self.toggle = False
        self.sent: list[tuple[int, bytes]] = []
        self.direct = bytearray()
        self.received = {MOTOR_RX: 0, RADIO_RX: 0, DISPLAY_RX: 0}
        self.written: list[tuple[int, bytes]] = []  # to the display
        self.ep = [0, 0]
        self.istr = 0
        self.address = None
        self.erased: list[int] = []
        self.unlock: list[int] = []
        self.sim = sim = ThumbSim(image, BASE)
        self.page = bytearray(saved if saved is not None else random.Random(1).randbytes(0x800))
        self.log = log if log is not None else [bytearray(b"\xff" * 0x800) for _ in LOG]
        self.pages = {SAVED: self.page, **dict(zip(LOG, self.log))}
        self.power_cut = None  # writes to flash that still succeed
        self.csr = 1 << 29 if watchdog else 0
        store, load = sim.write, sim.read

        def write(addr, size, value):
            addr &= 0xFFFFFFFF
            if 0x08000000 <= addr < 0x08080000:
                return self.program(addr, size, value)
            before = self.word(addr & ~3) if addr >= 0x40000000 else 0
            store(addr, size, value)
            self.wrote(addr, value, before)

        def read(addr, size):
            addr &= 0xFFFFFFFF
            page = self.pages.get(addr & ~0x7FF)
            if page is not None:
                return int.from_bytes(page[addr & 0x7FF:(addr & 0x7FF) + size], "little")
            return load(addr, size)

        sim.write, sim.read, sim.io = write, read, self.read
        sim.r[13] = load(BASE, 4)
        sim.r[15] = load(BASE + 4, 4) & ~1

    # -- registers --------------------------------------------------------------------
    @staticmethod
    def dma(channel, register):
        return 0x40020008 + 20 * (channel - 1) + register

    def word(self, addr):
        return sum(self.sim.ram.get(addr + i, 0) << (8 * i) for i in range(4))

    def poke(self, addr, value):
        for i in range(4):
            self.sim.ram[addr + i] = value >> (8 * i) & 0xFF

    def pins(self, port):
        return 0xFFFF & ~sum(1 << PRESSED[name][1] for name in self.held if PRESSED[name][0] == port)

    def level(self, port, pin):
        return self.word(port + 12) >> pin & 1

    def read(self, addr, value):
        if addr == RCC:
            ready = value & 1 | (value >> 16 & 1 and self.crystal) << 16 | (value >> 24 & 1) << 24
            return value & ~0x02020002 | ready << 1
        if addr == RCC + 4:
            return value & ~0xC | (value & 3) << 2
        if addr == RCC + 0x24:
            return self.csr
        if addr == TIM2 + 0x24:
            self.reads += 1
            self.us += 60
            return self.us & 0xFFFF
        if addr == SYSTICK and value & 1:
            self.toggle = not self.toggle  # two passes of the main loop per millisecond
            if self.toggle:
                self.ticks += 1
                self.us += 1000
                return value | 1 << 16
        if addr == ADC + 8:
            return value & ~0xC  # calibration is instant
        if addr == BKP:
            return self.starts
        return {GPIOA + 8: self.pins("A"), GPIOB + 8: self.pins("B"), GPIOC + 8: self.pins("C"), ADC: 2,
                ADC + 0x4C: 5 if self.power else 3000, USART1: 0xC0, FLASH + 12: 0, USB: self.ep[0],
                USB + 4: self.ep[1], USB + 0x44: self.interrupts()}.get(addr, value)

    def interrupts(self):
        for n in (0, 1):
            if self.ep[n] & 0x8080:
                return self.istr | 0x8000 | n
        return self.istr

    def wrote(self, addr, value, before):
        if addr == AIRCR:
            raise Restarted
        if addr == IWDG and value == 0xAAAA:
            self.kicks += 1
        if addr == BKP:
            self.starts = value
        for port in (GPIOA, GPIOB, GPIOC):
            if addr == port + 0x10:
                self.poke(port + 12, self.word(port + 12) | value & 0xFFFF)
            if addr == port + 0x14:
                self.poke(port + 12, self.word(port + 12) & ~value)
        if addr == self.dma(MOTOR_TX, 0) and value & 1:
            source, count = self.word(self.dma(MOTOR_TX, 12)), self.word(self.dma(MOTOR_TX, 4))
            self.sent.append((self.ticks, bytes(self.sim.ram[source + i] for i in range(count))))
            self.poke(self.dma(MOTOR_TX, 4), 0)
        if addr == self.dma(DISPLAY_TX, 0) and value & 1:
            source, count = self.word(self.dma(DISPLAY_TX, 12)), self.word(self.dma(DISPLAY_TX, 4))
            self.written.append((self.ticks, bytes(self.sim.ram[source + i] for i in range(count))))
            self.poke(self.dma(DISPLAY_TX, 4), 0)
        if addr == USART1 + 4:
            self.direct.append(value)
        if addr == FLASH + 4:
            self.unlock.append(value)
        if addr == FLASH + 16:
            if value & 0x80:
                self.unlock.clear()
            if value & 0x40:
                assert value == 0x42 and self.unlock == [0x45670123, 0xCDEF89AB]
                self.erased.append(self.word(FLASH + 20))
                self.pages[self.erased[-1]][:] = b"\xff" * 0x800
        if addr in (USB, USB + 4):
            n = (addr - USB) // 4
            now = self.ep[n]
            toggled = (now ^ value) & 0x7070
            self.ep[n] = toggled | value & 0x070F | now & value & 0x8080 | now & 0x0800
        if addr == USB + 0x44:
            self.istr &= value
        if addr == USB + 0x4C:
            self.address = value

    def program(self, addr, size, value):
        assert size == 2 and self.unlock and self.word(FLASH + 16) == 1
        page, at = self.pages[addr & ~0x7FF], addr & 0x7FF
        assert page[at:at + 2] == b"\xff\xff"
        if self.power_cut is not None:
            if not self.power_cut:
                raise PowerCut
            self.power_cut -= 1
        page[at:at + 2] = value.to_bytes(2, "little")

    # -- running ----------------------------------------------------------------------
    def until(self, done, limit=3_000_000):
        for _ in range(limit):
            if done():
                return self
            self.sim.step()
        raise SimError(f"gave up at pc {self.sim.r[15]:#x}")

    def run(self, ms):
        end = self.ticks + ms
        return self.until(lambda: self.ticks >= end, 200_000 + 20_000 * ms)

    def start(self):
        """Run to the main loop."""
        return self.until(lambda: self.ticks >= 2)

    def serial(self, channel, data):
        ring = self.word(self.dma(channel, 12))
        for byte in data:
            self.sim.ram[ring + self.received[channel] % 256] = byte
            self.received[channel] += 1
        self.poke(self.dma(channel, 4), 256 - self.received[channel] % 256)

    def feed(self, status=None, radio=None, times=1):
        """Fresh frames every 2 ms, as the other chips would."""
        for _ in range(times):
            if status:
                self.serial(MOTOR_RX, status)
            if radio:
                self.serial(RADIO_RX, radio)
            self.run(2)
        return self.report()

    # -- the computer -----------------------------------------------------------------
    def cell(self, offset):
        return PMA + 2 * offset

    def packet(self, n):
        """Collect the packet endpoint n offers, or None."""
        if self.ep[n] >> 4 & 3 != 3:
            return None
        at, count = self.word(self.cell(8 * n)), self.word(self.cell(8 * n + 2))
        data = b"".join((self.word(self.cell(at + i)) & 0xFFFF).to_bytes(2, "little") for i in range(0, count, 2))
        self.ep[n] = self.ep[n] & ~0x30 | 0x20 | 0x80
        self.ep[n] ^= 0x40
        return data[:count]

    def offer(self, n, data, setup=False):
        self.until(lambda: self.ep[n] >> 12 & 3 == 3 and not self.ep[n] & 0x8080)
        at = self.word(self.cell(8 * n + 4))
        for i in range(0, len(data), 2):
            self.poke(self.cell(at + i), int.from_bytes(data[i:i + 2], "little"))
        self.poke(self.cell(8 * n + 6), 0x8400 | len(data))
        self.ep[n] = self.ep[n] & ~0x3800 | 0x2000 | 0x8000 | setup << 11
        if setup:
            self.ep[n] = self.ep[n] & ~0x30 | 0x20
        self.until(lambda: not self.ep[n] & 0x8000)

    def next_packet(self):
        self.until(lambda: self.ep[0] >> 4 & 3 in (1, 3) and not self.ep[0] & 0x80, 200_000)
        return self.packet(0)

    def request(self, kind, request, value=0, index=0, length=0, data=None):
        """A control transfer. Returns the answer, or None if the wheel refused."""
        self.offer(0, bytes([kind, request]) + b"".join(v.to_bytes(2, "little") for v in (value, index, length)), True)
        for i in range(0, len(data or b""), 64):
            self.offer(0, data[i:i + 64])
        out = b""
        while True:
            part = self.next_packet()
            if part is None:
                return None
            self.until(lambda: not self.ep[0] & 0x80)
            out += part
            if not kind & 0x80 or len(part) < 64 or len(out) >= length:
                break
        if kind & 0x80:
            self.offer(0, b"")
        self.run(1)
        return out

    def connect(self):
        self.istr |= 0x400
        self.until(lambda: not self.istr & 0x400).run(2)  # computers wait at least 10 ms here
        assert self.request(0, 5, 9) == b"" and self.address == 0x89
        assert self.request(0, 9, 1) == b""
        self.run(3)
        return self

    def report(self):
        answer = self.request(0xA1, 1, 0x0101, 0, 57)
        assert len(answer) == 57 and answer[0] == 1
        return answer


def board(image, **options):
    return Board(image, **options).start()


@pytest.fixture
def ready(image):
    return board(image).connect()


def bits(report):
    return {8 * byte + bit for byte in (*range(16, 21), *range(37, 48)) for bit in range(8) if report[byte] >> bit & 1}


# -- starting, stopping and getting back to the loader --------------------------------------


def test_image_fits_and_every_interrupt_restarts(image):
    assert len(image) < 0x20000
    vectors = [int.from_bytes(image[i:i + 4], "little") for i in range(0, 84 * 4, 4)]
    assert vectors[0] == 0x2000F800 and len(set(vectors[2:])) == 1
    assert all(v & 1 and BASE < v < BASE + len(image) for v in vectors[1:])


def test_clock_links_and_power_rails(image):
    b = board(image)
    assert b.word(RCC + 4) & 0x3FFFFF == 0x1D840A and not b.word(RCC + 4) >> 22 & 1  # 72 MHz, USB at 48
    assert b.word(USART1 + 8) == 18 and b.word(USART3 + 8) == 39 and b.word(USART2 + 8) == 78
    assert [b.level(GPIOA, 8), b.level(GPIOA, 4), b.level(GPIOB, 14)] == [1, 1, 0]
    b = board(image, crystal=False)  # still runs, without USB
    assert b.word(USART1 + 8) == 16 and b.word(USART3 + 8) == 35 and b.word(USART2 + 8) == 69 and not b.word(RCC + 0x1C) >> 23 & 1


def test_stays_off_until_the_power_button(image):
    b = Board(image, watchdog=False)
    b.until(lambda: b.us > 200_000)
    assert not b.level(GPIOA, 8) and not b.level(GPIOA, 4)
    b.power = 1
    b.start()
    assert b.level(GPIOA, 8) and b.level(GPIOA, 4)


def skip_checks(b, name, checks):
    """Move a counter of the power button's checks, one per ms, on, after checking that it runs."""
    at = next(v for n, v in b.symbols.items() if n.split(".")[0] == name)
    assert 1 <= b.word(at) <= 60, b.word(at)
    b.poke(at, checks)


def test_the_power_button_works_as_in_stock(image):
    b = board(image).connect()
    b.held.add("POWER")
    b.run(240)
    assert 163 not in bits(b.report())  # button 36 needs 250 ms
    b.run(20)
    assert 163 in bits(b.report()) and b.level(GPIOA, 8)
    b.held.clear()
    b.run(40)
    assert 163 in bits(b.report())  # and 50 to go away
    b.run(20)
    assert not bits(b.report()) and b.level(GPIOA, 8)
    b.held.add("POWER")
    b.run(100)
    b.held.clear()
    for _ in range(4):  # a tap does nothing
        b.run(20)
        assert not bits(b.report())
    b.held.add("POWER")
    b.power = 1
    b.run(50)
    skip_checks(b, "power_low", 2900)  # 3 seconds switch off
    b.run(60)
    assert b.level(GPIOA, 8)
    b.until(lambda: not b.level(GPIOA, 8))
    b.until(lambda: not b.level(GPIOA, 4))
    now = b.us
    b.until(lambda: b.us > now + 100_000)  # waits while the button is still down
    b.held.clear()
    b.power = 0
    with pytest.raises(Restarted):
        b.until(lambda: False)


@pytest.mark.parametrize("way", ["endpoint", "request", "buttons", "failed starts"])
def test_ways_back_to_the_loader(image, way):
    saved = random.Random(2).randbytes(0x800)
    if way == "buttons":
        b = Board(image, held=("VIEW", "MENU"), watchdog=False, saved=saved)
    elif way == "failed starts":
        b = Board(image, starts=3, saved=saved)
    else:
        b = Board(image, saved=saved).start().connect()
    with pytest.raises(Restarted):
        if way == "endpoint":
            b.offer(1, b"\x67\x64" + bytes(62))
        elif way == "request":
            b.request(0x21, 9, 0x0267, 0, 2, b"\x67\x64")
        b.until(lambda: False)
    assert bytes(b.direct) == b"\x36\x02\x03"  # the other chips are told first
    assert b.page == b"\x01" + saved[1:] and len(b.erased) == 1 and not b.unlock and b.starts == 0


def without_block(image, number):
    return image[:56 * number] + b"\xff" * 56 + image[56 * number + 56:]


@pytest.mark.parametrize("block", [1, 3, 13, 100, 200, -1])
def test_a_damaged_program_asks_for_the_loader(image, block):
    block %= (len(image) + 55) // 56
    saved = random.Random(2).randbytes(0x800)
    b = Board(without_block(image, block)[:len(image)], saved=saved)
    with pytest.raises(Restarted):
        b.until(lambda: False)
    assert b.page == b"\x01" + saved[1:] and b.erased == [SAVED] and not b.unlock
    again = Board(without_block(image, block)[:len(image)], saved=bytes(b.page))
    with pytest.raises(Restarted):
        again.until(lambda: False)
    assert not again.erased  # a loader that ignored the note must not wear out the flash


def test_the_self_check_comes_first(image):
    """The update model counts on this many bytes and no more."""
    from openvelocity.updater_sim import SELF_CHECK_BYTES
    first = min(at for at in Board.symbols.values() if at > Board.symbols["check_program"])
    assert first - BASE <= SELF_CHECK_BYTES < first - BASE + 56


def test_other_commands_do_not_reach_the_loader(ready):
    for data in (b"\x67", b"\x67\x65", b"\x66\x64", b"\x01\x64", bytes(64), b"\x24\x64"):
        ready.offer(1, data)
    ready.run(20)
    assert not ready.direct and not ready.erased


def test_start_counter(image):
    b = board(image, starts=1)
    assert b.starts == 2
    # Skip most of the ten seconds: the counter is cleared only after them.
    b.run(20)
    assert b.starts == 2
    b.poke(b.symbols["now_ms"], 9_990)
    b.run(20)
    assert b.starts == 0


# -- USB ------------------------------------------------------------------------------------


def parse_reports(descriptor):
    """Sizes in bits by (kind, report number), and the buttons declared."""
    sizes, state, i, report, buttons, use, page = {}, {}, 0, 0, set(), [], 0
    while i < len(descriptor):
        head = descriptor[i]
        size = (0, 1, 2, 4)[head & 3]
        value = int.from_bytes(descriptor[i + 1:i + 1 + size], "little")
        i += 1 + size
        tag = head & 0xFC
        if tag == 0x84:
            report = value
        elif tag == 0x04:
            page = value
        elif tag in (0x18, 0x28):
            use.append(value)
        elif tag in (0x80, 0x90, 0xB0):
            key = {0x80: "in", 0x90: "out", 0xB0: "feature"}[tag], report
            sizes[key] = sizes.get(key, 0) + state[0x74] * state[0x94]
            if page == 9 and not value & 1:
                assert len(range(use[0], use[1] + 1)) == state[0x94]
                buttons |= set(range(use[0], use[1] + 1))
            use = []
        elif tag in (0xA0, 0xC0):
            use = []
        else:
            state[tag] = value
    return sizes, buttons


def test_computer_can_identify_the_wheel(ready):
    device = ready.request(0x80, 6, 0x0100, 0, 64)
    assert len(device) == 18 and device[8:12] == bytes.fromhex("f5107770")  # the stock number, the owner's choice for the test build (decision 0018)
    config = ready.request(0x80, 6, 0x0200, 0, 255)
    assert len(config) == 41 == int.from_bytes(config[2:4], "little")
    assert ready.request(0x80, 6, 0x0200, 0, 9) == config[:9]
    length = int.from_bytes(config[25:27], "little")
    descriptor = ready.request(0x81, 6, 0x2200, 0, length)
    assert len(descriptor) == length and ready.request(0x81, 6, 0x2200, 0, 4096) == descriptor
    sizes, buttons = parse_reports(descriptor)
    assert sizes["feature", 0x50] == 32 * 8
    assert sizes["in", 1] == 56 * 8 and sizes["in", 0x4E] == 8 and sizes["feature", 0x4F] == 112 * 8 and sizes["out", 0x67] == 63 * 8
    assert buttons == set(range(1, 125))
    names = [ready.request(0x80, 6, 0x0300 + i, 0, 255) for i in (1, 2)]
    assert all(n[0] == len(n) and n[1] == 3 for n in names)
    assert [n[2:].decode("utf-16-le") for n in names] == ["OpenVelocity", "OpenVelocity wheel (test build)"]
    assert ready.request(0x80, 6, 0x0303, 0, 255) is None


def test_requests_we_do_not_support_are_refused_and_the_next_one_works(ready):
    for kind, request, value in ((0xC0, 0x90, 4), (0x80, 6, 0x0600), (0, 9, 2), (0xA1, 1, 0x0305), (0x40, 1, 0)):
        assert ready.request(kind, request, value, 0, 0 if not kind & 0x80 else 64) is None
        assert ready.request(0x80, 8, 0, 0, 1) == b"\x01"
    assert ready.request(0x80, 0, 0, 0, 2) == b"\x01\0"


def test_random_requests_never_stop_the_wheel(ready):
    rng = random.Random(9)
    for _ in range(120):
        kind, request = rng.randrange(256), rng.randrange(13)
        if (kind, request) in ((0, 5), (0, 9)):
            continue
        ready.offer(0, bytes([kind, request, *rng.randbytes(6)]), True)
        ready.run(1)
        ready.packet(0)
        ready.run(1)
    ready.connect()
    assert ready.report()[0] == 1


def test_reports_go_out_only_on_change_and_none_are_lost_in_sleep(ready):
    ready.packet(1)  # the state at connection
    ready.run(20)
    assert ready.packet(1) is None
    ready.held.add("SHARE")
    ready.run(3)
    got = ready.packet(1)
    assert len(got) == 57 and bits(got) == {146}
    ready.istr |= 0x800  # the computer sleeps
    ready.held.clear()
    ready.run(30)
    assert ready.packet(1) is None
    ready.istr |= 0x1000
    ready.run(5)
    assert bits(ready.packet(1)) == set()
    assert ready.request(0x21, 10, 25 << 8) == b""  # "again every 100 ms, please"
    came = []
    for _ in range(330):
        ready.run(1)
        if ready.packet(1):
            came.append(ready.ticks)
    assert len(came) == 3 and {b - a for a, b in zip(came, came[1:])} <= {99, 100, 101}


# -- the other chips ------------------------------------------------------------------------


def test_aligns_the_motor_then_sends_settings(ready):
    ready.run(45)
    assert ready.sent and all(m == b"\x45\x0f\0\0" for _, m in ready.sent)
    ready.sent.clear()
    ready.feed(motor_status(flags=4), times=15)  # finding its position: leave it alone
    assert all(m == b"\x45\x0f\0\0" for _, m in ready.sent[:1]) and len(ready.sent) <= 1
    ready.sent.clear()
    ready.feed(motor_status(500), times=200)
    frames = [m for _, m in ready.sent if m[0] == 0x45]

    def settings(strength):
        return with_sum(b"\x45\x01\0\0" + (900).to_bytes(2, "little") + bytes([0, strength, 100, strength, strength, 0, 0, 0, 0, 0]))

    assert [f[:15] for f in frames] == [settings(min(i, 25))[:15] for i in range(len(frames))]  # half a second to full


def test_tells_the_motor_whether_a_rim_is_there(ready):
    """As in stock, where every rim message sets the count of settings back to 0 and the mark goes after 15 (EV-389)."""
    def marks():
        ready.sent.clear()
        ready.feed(motor_status(500), times=250)
        return [m[15] for _, m in ready.sent if m[:2] == b"\x45\x01"]
    marks()
    assert set(marks()) == {0}
    ready.feed(radio=radio_frame(rim_block()))
    after = marks()
    assert after[0] == 1 and after[-1] == 0 and 13 <= sum(after) <= 16


def test_steering(ready):
    x = {p: int.from_bytes(ready.feed(motor_status(p))[1:3], "little", signed=True)
         for p in (0, 1, -1, 10_000, -10_000, 20_475, -20_475, 99_999, -99_999)}
    assert x[0] == 0 and x[99_999] == -32768 and x[-99_999] == 32767
    assert x[20_475] == -32768 and x[-20_475] == 32767 and abs(x[10_000] + 16003) < 3
    assert int.from_bytes(ready.feed(motor_status(10_000, flags=0))[1:3], "little") == 0  # not aligned yet


def test_finds_status_frames_in_a_noisy_stream(ready):
    rng = random.Random(5)
    for _ in range(30):
        position = rng.randrange(-20_000, 20_000)
        noise = rng.choice([b"", b"\x1e\x03\0", b"\x25", b"\x25\x01", rng.randbytes(rng.randrange(40))])
        ready.serial(MOTOR_RX, noise)
        got = int.from_bytes(ready.feed(motor_status(position))[1:3], "little", signed=True)
        assert abs(got + position * 32767 / 20475) <= 1.01


def test_damaged_frames_are_ignored(ready):
    frame = bytearray(motor_status(5000, pedals=(60000, 0, 0)))
    frame[14] ^= 1
    assert ready.feed(bytes(frame))[1:13] == bytes(12)
    radio = bytearray(radio_frame(rim_block(b"\xff\xff\xff"), pedal_block(1, 2, 3), panel_block(b"\xff" * 6)))
    for at in (5, 26, 36):
        radio[at] ^= 0x10
    assert ready.feed(radio=bytes(radio))[1:] == bytes(56)


def test_nothing_sticks_when_a_device_goes_quiet(ready):
    status = motor_status(4000, panel=b"\x20\0\0\0\0", pedals=(50_000, 0, 0))
    radio = radio_frame(rim_block(b"\xff\xff\xf0"), pedal_block(0, 40_000, 0))
    report = ready.feed(status, radio, times=3)
    assert report[7:11] != bytes(4) and len(bits(report)) > 10
    ready.run(520)
    assert ready.report()[1:] == bytes(56)
    assert ready.feed(status, radio)[7:11] == report[7:11]


def test_paddles_learn_their_range(ready):
    def pull(left, right=1000):
        return ready.feed(radio=radio_frame(rim_block(paddles=(left, right))), times=3)

    pull(1000), pull(1000)
    assert pull(1100)[21:23] == b"\0\0"
    assert pull(3000)[21:25] == b"\xff\xff\0\0"
    half = pull(2000)
    value = int.from_bytes(half[21:23], "little")
    assert 30_000 < value < 34_000 and half[11:13] == half[21:23] and half[5:7] == b"\0\0"  # shares the clutch
    assert pull(1000, 3000)[5:7] == b"\xff\xff"


def test_toggle_switch_makes_one_short_press(ready):
    states = [148 in bits(ready.feed(motor_status(panel=b"\x01\0\0\0\0"))) for _ in range(40)]
    assert states[0] and not states[-1] and sum(a != b for a, b in zip(states, states[1:])) == 1
    assert 148 not in bits(ready.feed(motor_status(), times=3))


def test_rim_dials(ready):
    for dials, pair in (((1, 0), {143}), ((-1, 0), {142}), ((0, 1), {298}), ((0, -1), {297})):
        ready.feed(radio=radio_frame(rim_block(dials=dials)))
        assert bits(ready.report()) == pair
        ready.feed(radio=radio_frame(rim_block()), times=30)
        assert bits(ready.report()) == set()


def test_shifter_and_handbrake(ready):
    gear = ready.feed(radio=radio_frame(accessories=b"\x04\x04\0\0" + bytes(4), types=b"\x02\0"))
    assert bits(gear) == {307}
    assert bits(ready.feed(motor_status(accessory=b"\0\x10\0\0" + bytes(4), types=0x20))) >= {313}
    ready.run(510)
    brake = ready.feed(motor_status(accessory=bytes(4) + b"\0\x08\x80\x01", types=0x02))
    assert brake[5:7] == b"\x01\x80"


# -- side by side with the stock main program (needs a private copy) ------------------------


@pytest.fixture(scope="module")
def stock_main():
    path = Path(resolve_archive()) / "firmware" / "VelocityOneTuner_Firmware.bin"
    if not path.exists():
        pytest.skip("no private stock firmware configured")
    return path.read_bytes()[0x48000:]


def stock_steering(program, position):
    """What stock's control routine stores for a 900 degree range, before its report routine."""
    sim = ThumbSim(program, BASE)
    for at, value in ((0x2000A468, position), (0x20000268, 40_950), (0x2000026C, 20_475)):
        for i, byte in enumerate(value.to_bytes(4, "little", signed=True)):
            sim.ram[at + i] = byte
    sim.run(0x08013C02, 0x08013C96)
    return sim.ram[0x200005D2], sim.ram[0x200005D3]


def stock_report(program, status, radio, own, steering=(0xFF, 0x7F)):
    """Stock's report routine on the same frames, with default button assignments."""
    sim = ThumbSim(program, BASE)
    load, store = sim.read, sim.write
    # Stock was built for unaligned access. Ours isn't, so only this copy allows it.
    sim.read = lambda a, n: sum(load(a + i, 1) << 8 * i for i in range(n))
    sim.write = lambda a, n, v: [store(a + i, 1, v >> 8 * i & 0xFF) for i in range(n)]
    for at, data in ((0x2000A464, status), (0x2000A2AC, radio)):
        for i, byte in enumerate(data):
            sim.ram[at + i] = byte
    sim.ram[0x20000221], sim.ram[0x200008BA] = "GUIDE" in own, "SHARE" in own
    sim.ram[0x200005D0] = ("VIEW" in own) << 3 | ("MENU" in own) << 2
    sim.ram[0x200005D2], sim.ram[0x200005D3] = steering
    sim.stubs.update({0x08022AD0: lambda s: 1, 0x08023DB6: lambda s: 0, 0x0802128E: lambda s: 0,
                      0x08025BB6: lambda s: 0, 0x080155B4: lambda s: 0, 0x0802135C: lambda s: 0})
    # Finish shifter mode changes at once instead of after 500 calls.
    for i in range(16):
        sim.ram[0x2000A538 + i] = 0xFF if i % 4 < 2 else 0
    sim.call(0x08016C64)
    return bytes(sim.ram.get(0x20009C58 + i, 0) for i in range(57))


def test_same_buttons_as_stock_for_random_input(ready, stock_main):
    rng = random.Random(6)
    for _ in range(25):
        panel = bytes([rng.randrange(256) & 0xE0, rng.randrange(2), *rng.choices((0, 0, 2, 5, 0xFE, 0xF0), k=3)])
        wired = rng.random() < 0.5
        pad = rng.choice((0, 1, 2, 3, 4, 6, 8, 9, 12)) << 4
        rim = rim_block(bytes([rng.randrange(256), rng.randrange(256), pad]))
        values = [rng.randrange(65536) for _ in range(3)]
        shifter = rng.choice((bytes([1 << rng.randrange(8), 4, 0, 0]), bytes([0, rng.choice((0, 0x10, 0x20, 1)), 0, 0]),
                              bytes([0, 8, *rng.randbytes(2)])))
        status = motor_status(panel=panel if wired else bytes(5), pedals=values if wired else (0, 0, 0),
                              accessory=shifter + bytes(4) if wired else bytes(8), types=0x20 if wired else 0)
        radio = radio_frame(rim, pedal_block(*([0] * 3 if wired else values)),
                            panel_block(bytes(6) if wired else panel + b"\0"),
                            bytes(8) if wired else shifter + bytes(4), b"\0\0" if wired else b"\x02\0")
        ready.held = {n for n in ("VIEW", "MENU", "SHARE", "GUIDE") if rng.random() < 0.4}
        ready.run(20)
        ready.feed(motor_status(), radio_frame(rim_block(), pedal_block(), panel_block(), types=b"\x02\0"), times=2)
        ours = ready.feed(status, radio, times=2)
        theirs = stock_report(stock_main, status, radio, ready.held)
        assert [(i, a, b) for i, (a, b) in enumerate(zip(ours, theirs)) if a != b and i not in (4,)] == []


def test_same_steering_as_stock(ready, stock_main):
    rng = random.Random(7)
    radio = radio_frame()
    for position in (0, 1, -1, 20_474, 20_475, 20_476, -20_475, -20_476, *(rng.randrange(-25_000, 25_000) for _ in range(40))):
        status = motor_status(position)
        theirs = stock_report(stock_main, status, radio, (), stock_steering(stock_main, position))
        assert ready.feed(status)[1:3] == theirs[1:3], position
