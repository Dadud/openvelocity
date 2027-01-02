"""Our own control-panel firmware, run on a simulated board and compared with stock."""
from pathlib import Path
import random
import sys

import pytest

from openvelocity.config import resolve_archive
from openvelocity.thumb_sim import SimError, ThumbSim

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
from build import build, find_tool  # noqa: E402

BASE = 0x08010000
GPIOA, GPIOB, TIM1, TIM2 = 0x40010800, 0x40010C00, 0x40012C00, 0x40000000
RCC, SYSTICK, AIRCR, IWDG = 0x40021000, 0xE000E010, 0xE000ED0C, 0x40003000
RX, TX, LIGHTS = 6, 7, 3  # DMA channels
IDLE_A, IDLE_B = 0xFFFF, 0xFFFF & ~(1 << 14)  # nothing pressed
# name: (port, pin, report byte, bit)
BUTTONS = {"T1": ("B", 14, 2, 0), "T2": ("B", 4, 2, 1), "T3": ("B", 5, 2, 2), "T4": ("B", 6, 2, 3),
           "T5": ("B", 7, 2, 4), "B1": ("B", 13, 2, 5), "B2": ("B", 8, 2, 6), "B3": ("A", 15, 2, 7),
           "B4": ("B", 3, 3, 0)}


@pytest.fixture(scope="module")
def image(tmp_path_factory):
    if not find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    return build("panel", tmp_path_factory.mktemp("panel")).read_bytes()


class Restarted(Exception):
    pass


class Board:
    """The panel chip's surroundings: clocks that start, pins, serial DMA and a 1 ms tick."""

    LOOPS_PER_MS = 4

    def __init__(self, image: bytes, crystal: bool = True):
        self.crystal = crystal
        self.a, self.b, self.dial1, self.dial3 = IDLE_A, IDLE_B, 0, 0
        self.reports: list[bytes] = []
        self.lights: list[tuple[int, int, int]] | None = None
        self.ms = self.polls = self.received = self.kicks = 0
        self.sim = sim = ThumbSim(image, BASE)
        sim.io = self.read
        store = sim.write

        def write(addr, size, value):
            store(addr, size, value)
            self.wrote(addr, value)

        sim.write = write
        sim.r[13] = sim.read(BASE, 4)
        sim.r[15] = sim.read(BASE + 4, 4) & ~1
        self.run(8)

    @staticmethod
    def dma(channel: int, register: int) -> int:
        return 0x40020008 + 20 * (channel - 1) + register

    def word(self, addr: int) -> int:
        return sum(self.sim.ram.get(addr + i, 0) << (8 * i) for i in range(4))

    def poke(self, addr: int, value: int) -> None:
        for i in range(4):
            self.sim.ram[addr + i] = value >> (8 * i) & 0xFF

    def read(self, addr: int, value: int) -> int:
        if addr == RCC:
            ready = value & 1 | (value >> 16 & 1 and self.crystal) << 16 | (value >> 24 & 1) << 24
            return value & ~0x02020002 | ready << 1
        if addr == RCC + 4:
            return value & ~0xC | (value & 3) << 2
        if addr == SYSTICK and value & 1:
            self.polls += 1
            if self.polls % self.LOOPS_PER_MS == 0:
                self.ms += 1
                return value | 1 << 16
        return {GPIOA + 8: self.a, GPIOB + 8: self.b, TIM2 + 0x24: self.dial1 & 0xFFFF,
                TIM1 + 0x24: self.dial3 & 0xFFFF}.get(addr, value)

    def wrote(self, addr: int, value: int) -> None:
        if addr == AIRCR:
            assert value == 0x05FA0004
            raise Restarted
        if addr == IWDG and value == 0xAAAA:
            self.kicks += 1
        for channel in (TX, LIGHTS):
            if addr == self.dma(channel, 0) and value & 1:
                source, count = self.word(self.dma(channel, 12)), self.word(self.dma(channel, 4))
                data = bytes(self.sim.ram[source + i] for i in range(count))
                self.poke(self.dma(channel, 4), 0)  # sent
                if channel == TX:
                    assert self.word(self.dma(TX, 8)) == 0x40004404
                    self.reports.append(data)
                else:
                    self.show(data)

    def show(self, wave: bytes) -> None:
        bits = [25 < width for width in wave[:18 * 24]]
        assert set(wave[:18 * 24]) <= {25, 58} and not any(wave[18 * 24:]) and len(wave) == 672
        raw = [int("".join("01"[b] for b in bits[i:i + 8]), 2) for i in range(0, 432, 8)]
        self.lights = [(raw[i + 1], raw[i], raw[i + 2]) for i in range(0, 54, 3)]

    def run(self, ms: int) -> None:
        end = self.ms + ms
        for _ in range(ms * 20_000 + 1_200_000):
            if self.ms >= end:
                return
            self.sim.step()
        raise SimError("the main loop stopped")

    def send(self, message: bytes) -> None:
        """Bytes from the wheel base, through the receive ring."""
        ring = self.word(self.dma(RX, 12))
        for byte in message:
            self.sim.ram[ring + self.received % 256] = byte
            self.received += 1
        self.poke(self.dma(RX, 4), 256 - self.received % 256)
        self.run(4)

    def settle(self) -> bytes:
        self.run(25)
        return self.reports[-1]


def test_fits_its_slot_and_has_no_live_interrupts(image):
    assert len(image) < 0x9000
    vectors = [int.from_bytes(image[i:i + 4], "little") for i in range(0, 84 * 4, 4)]
    assert vectors[0] == 0x20004000 and len(set(vectors[2:])) == 1
    assert all(v & 1 and BASE < v < BASE + len(image) for v in vectors[1:])


def test_pins_and_clock(image):
    board = Board(image)
    assert board.word(RCC + 4) & 0x3FFFFF == 0x1D0402  # crystal x 9, APB1 halved, running on it
    assert board.word(0x40004408) == 39
    # Pins as stock leaves them; stock also sets PA11 to PA14 and PB9 to PB11, which we don't use.
    assert board.word(GPIOA) == 0x88444B88 and board.word(GPIOA + 4) & 0xF0000FFF == 0x80000888
    assert board.word(GPIOB) & 0xFFFFF000 == 0x88888000 and board.word(GPIOB + 4) & 0xFFFF000F == 0x88880008
    assert Board(image, crystal=False).word(0x40004408) == 35  # still talks on the internal clock


def test_reports_every_5_ms_and_feeds_the_watchdog(image):
    board = Board(image)
    board.reports.clear()
    before = board.kicks
    board.run(100)
    assert len(board.reports) == 20 and board.kicks - before == 100
    assert board.reports[-1] == bytes.fromhex("80360000000000 01b700".replace(" ", ""))


@pytest.mark.parametrize("name", BUTTONS)
def test_each_button_sets_its_own_bit(image, name):
    port, pin, byte, bit = BUTTONS[name]
    board = Board(image)
    if port == "A":
        board.a ^= 1 << pin
    else:
        board.b ^= 1 << pin
    report = board.settle()
    expected = [0, 0]
    expected[byte - 2] |= 1 << bit
    if name == "B1":
        expected[1] |= 0x80
    assert list(report[2:4]) == expected
    board.a, board.b = IDLE_A, IDLE_B
    assert board.settle()[2:4] == b"\0\0"


def test_contact_bounce_makes_one_press(image):
    board = Board(image)
    board.reports.clear()
    for level in (1, 0, 1, 0, 0, 1, 1):
        board.b = IDLE_B & ~(level << 4)
        board.run(1)
    board.run(30)
    states = [r[2] >> 1 & 1 for r in board.reports]
    assert sum(a != b for a, b in zip([0] + states, states)) == 1 and states[-1] == 1


def test_update_command_restarts_into_the_loader(image):
    with pytest.raises(Restarted):
        Board(image).send(b"\x36\x02\x03")
    board = Board(image)
    for near_miss in (b"\x36\x02", b"\x36\x02\x04", b"\x00\x36\x02\x03"):
        board.send(near_miss)
    # ...and it still works after a lot of other traffic has wrapped the receive ring.
    for _ in range(40):
        board.send(bytes(range(9)))
    with pytest.raises(Restarted):
        board.send(b"\x36\x02\x03")


def test_light_commands(image):
    board = Board(image)
    assert board.lights == [(0, 40, 0)] * 18, "green at first: this is how a person sees that it is ours"
    body = bytes((3, 0x21, 10, 20, 30))
    board.send(body + sum(body).to_bytes(2, "little"))
    assert board.lights == [(0, 40, 0)] * 18
    board.run(1000)
    assert board.lights == [(10, 20, 30)] * 18
    board.send(body[:2] + b"\xff\xff\xff" + b"\0\0")  # bad checksum: ignored
    assert board.lights == [(10, 20, 30)] * 18
    board.send(b"\x45\xa0\x01")
    assert board.lights == [(200, 200, 0)] * 18
    board.send(b"\x45\xa0\x00")
    assert board.lights == [(0, 0, 0)] * 18


def test_middle_dial_counts_both_ways(image):
    board = Board(image)
    turn = (0b11, 0b01, 0b00, 0b10, 0b11)
    moves = []
    for sequence in (turn, turn[::-1]):
        board.reports.clear()
        for level in sequence:
            board.a = IDLE_A & ~0xC0 | level << 6
            board.run(1)
        board.run(120)
        moves.append({r[5] for r in board.reports} - {0})
    assert all(len(m) == 1 for m in moves)
    assert (min(moves[0]) + min(moves[1])) % 256 == 0


# -- side by side with the stock panel program (needs a private copy) ---------------------


class Stock:
    """The stock program's 5 ms routine, on the same pins."""

    def __init__(self, program: bytes):
        self.sim = ThumbSim(program, BASE, sp=0x20004D00)
        for i, byte in enumerate(bytes.fromhex("80360000000000010000")):
            self.sim.ram[0x2000006C + i] = byte
        self.a, self.b, self.dial1, self.dial2, self.dial3 = IDLE_A, IDLE_B, 0, 0, 0
        self.sim.io = lambda addr, value: {
            GPIOA + 8: self.a, GPIOB + 8: self.b, TIM2 + 0x24: self.dial1 % 9600,
            TIM1 + 0x24: self.dial3 % 9600}.get(addr, value)
        self.sent: list[bytes] = []
        self.sim.stubs[0x08013CC4] = lambda s: self.sent.append(
            bytes(s.ram[s.r[0] + i] for i in range(s.r[1])))

    def sample(self) -> bytes:
        self.sim.ram[0x2000009C] = self.dial2 & 0xFF
        self.sim.ram[0x20000080] = ~self.b >> 13 & 1  # set by the stock pin interrupt
        self.sim.call(0x0801098C)
        return self.sent[-1]


@pytest.fixture(scope="module")
def stock_panel():
    path = Path(resolve_archive()) / "firmware" / "VelocityOneTuner_Firmware.bin"
    if not path.exists():
        pytest.skip("no private stock firmware configured")
    return path.read_bytes()[0x39000:0x42000]


def test_same_report_as_stock_for_random_buttons(image, stock_panel):
    ours, stock, rng = Board(image), Stock(stock_panel), random.Random(3)
    for _ in range(60):
        ours.a = stock.a = rng.randrange(0x10000) | 0xC0
        ours.b = stock.b = rng.randrange(0x10000)
        assert ours.settle() == stock.sample()


def test_same_dial_movement_as_stock(image, stock_panel):
    ours, stock, rng = Board(image), Stock(stock_panel), random.Random(4)
    for _ in range(25):
        steps = (4 * rng.randrange(-5, 6), 4 * rng.randrange(-5, 6))
        for board in (ours, stock):
            board.dial1 += steps[0]
            board.dial3 += steps[1]
        ours.reports.clear()
        ours.run(110)
        reports = [stock.sample() for _ in range(22)]
        # Each movement shows up once, for 11 reports. The two programs may start it at
        # different moments, so compare what is reported, not when.
        for byte in (4, 6):
            want = [r[byte] for r in reports if r[byte]]
            got = [r[byte] for r in ours.reports if r[byte]]
            assert set(got) == set(want) and len(want) == (11 if want else 0) and len(got) <= 11
