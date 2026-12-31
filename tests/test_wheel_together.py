"""Our main program with the stock control panel, as after a first install: only the main chip is ours.

The stock panel, motor and main programs run in simulation from the private archive; skipped without it.
"""
from pathlib import Path
import random

import pytest

from openvelocity.config import resolve_archive
from openvelocity.motor_bench import PART as MOTOR_PART
from openvelocity.settings import Bind, Way, Ways
from openvelocity.thumb_sim import ThumbSim
from test_controls import SPARE_1, bind
from test_main_firmware import (BASE, MOTOR_RX, RADIO_RX, bits, image, motor_status, pedal_block,  # noqa: F401
                                radio_frame, ready, rim_block, stock_report)
from test_main_menu import B, DASH, FORCE, NONE, wheel  # noqa: F401
from test_panel_firmware import BUTTONS, IDLE_A, IDLE_B, Stock

TOGGLES = ("T1", "T2", "T3", "T4", "T5")
REPORT_BIT = {name: 18 * 8 + 4 + i for i, name in enumerate(BUTTONS)}
RESTART = b"\x36\x02\x03"


@pytest.fixture(scope="module")
def stock():
    path = Path(resolve_archive()) / "firmware" / "VelocityOneTuner_Firmware.bin"
    if not path.exists():
        pytest.skip("no private stock firmware configured")
    return path.read_bytes()


class MotorChip:
    """Only the part of the stock motor program that passes an accessory's message on."""

    def __init__(self, program: bytes):
        self.sim = sim = ThumbSim(program, 0x08006000)
        self.flags, self.status, self.received = (sim.read(a, 4) for a in (0x0800FEDC, 0x0800FEE0, 0x0800FEE8))
        sim.stubs[0x08009308] = lambda s: 1000  # the time
        load, store = sim.read, sim.write  # this chip allows unaligned access
        sim.read = lambda a, n: sum(load(a + i, 1) << 8 * i for i in range(n))
        sim.write = lambda a, n, v: [store(a + i, 1, v >> 8 * i & 0xFF) for i in range(n)]

    def forward(self, frame: bytes) -> bytes:
        """The panel's bytes 8 to 13 of the status message that goes to the main chip."""
        ram = self.sim.ram
        for i, byte in enumerate(frame):
            ram[self.received + i] = byte
        ram[self.flags] = 1
        self.sim.run(0x0800FC20, 0x0800FD36)
        return bytes(ram.get(self.status + i, 0) for i in range(8, 14))


class Together:
    """A wheel with the stock panel, wired or by radio. The panel reports every 5 ms.

    Radio frames come every 2 ms: the simulated main loop is too slow to see the pause between closer ones.
    """

    def __init__(self, wheel, stock, wired):  # noqa: F811
        self.wheel, self.b, self.wired = wheel, wheel.b, wired
        self.panel, self.motor = Stock(stock[0x39000:0x42000]), MotorChip(stock[MOTOR_PART])
        self.on: set[str] = set()
        self.frame = self.panel.sample()

    def messages(self, rim=NONE):
        if self.wired:
            passed = self.motor.forward(self.frame)
            return motor_status(panel=passed[:5], types=0x20 | passed[5]), radio_frame(rim_block(rim))
        return motor_status(), radio_frame(rim_block(rim), pedal_block(), self.frame, types=b"\2\0")

    def run(self, ms, rim=NONE, each=None):
        self.panel.a, self.panel.b = IDLE_A, IDLE_B
        for name in self.on:
            port, pin, _, _ = BUTTONS[name]
            if port == "A":
                self.panel.a ^= 1 << pin
            else:
                self.panel.b ^= 1 << pin
        for i in range(ms):
            if i % 5 == 0:
                self.frame = self.panel.sample()
                status, radio = self.messages(rim)
            self.b.serial(MOTOR_RX, status)
            if i % 2 == 0:
                self.b.serial(RADIO_RX, radio)
            self.b.run(1)
            for _, sent in self.b.written:  # the display answers as usual
                self.b.serial(6, self.wheel.panel.take(sent))
            self.b.written.clear()
            if each:
                each(i)
        return self

    def switches(self):
        shown = bits(self.b.report())
        return {name for name, bit in REPORT_BIT.items() if bit in shown}


@pytest.fixture(params=["wired", "radio"])
def both(request, wheel, stock):  # noqa: F811
    return Together(wheel, stock, request.param == "wired")


def test_every_button_of_the_stock_panel_reaches_the_game(both):
    for name in BUTTONS:
        both.on = {name}
        assert both.run(12).switches() == {name}
        both.on = set()
        both.run(60 if name in TOGGLES else 12)
        assert both.switches() == set()


def test_a_flipped_switch_taps_once(both):
    both.on = {"T3"}
    assert both.run(12).switches() == {"T3"}
    both.run(100)
    assert both.switches() == set()  # the game got a tap, as with stock
    both.on = set()
    both.run(15)
    assert both.switches() == set()


def test_a_bind_follows_the_stock_panels_switch(both):
    bind(both.wheel, Bind("t4", "button_101"))
    both.on = {"T4"}
    both.run(150)
    assert both.wheel.game() == {SPARE_1}
    both.on = set()
    both.run(12)
    assert both.wheel.game() == set()


def test_the_screen_stays_open_while_the_switch_is_on(both):
    bind(both.wheel, ways=Ways(toggle=Way("t2")))
    both.on = {"T2"}
    both.run(60)
    assert both.wheel.panel.page == FORCE
    both.run(100)
    assert both.wheel.panel.page == FORCE and both.switches() == set()
    both.on = set()
    both.run(60)
    assert both.wheel.panel.page == DASH


def test_dials_of_the_stock_panel_read_as_in_stock(both, stock):
    main, rng, seen = stock[0x48000:], random.Random(5), 0
    for _ in range(4):
        both.panel.dial1 += 4 * rng.choice((-3, -1, 1, 3))
        both.panel.dial3 += 4 * rng.choice((-3, -1, 1, 3))
        for _ in range(5):
            both.run(15)
            theirs = bits(stock_report(main, *both.messages(), set()))
            assert bits(both.b.report()) == theirs
            seen += bool(theirs)
        both.run(45)
        assert not bits(both.b.report())
    assert seen >= 4


def test_a_lost_panel_lets_go(both):
    both.on = {"B2"}
    assert both.run(12).switches() == {"B2"}
    if both.wired:
        both.frame = bytes(10)
        for _ in range(110):
            both.b.run(1)  # the motor chip went quiet altogether
    else:
        for _ in range(510):
            both.b.serial(MOTOR_RX, motor_status())
            both.b.run(1)
    assert both.switches() == set()


def test_the_stock_panel_obeys_our_way_back(stock):
    """The three bytes our program sends on its way to the loader (test_ways_back_to_the_loader)."""
    panel = Stock(stock[0x39000:0x42000]).sim
    restarts = []
    panel.stubs.update({0x080139AE: lambda s: 0, 0x080141C8: lambda s: restarts.append(1) or 0,
                        0x08010EFC: lambda s: 0})
    for message, want in ((b"\x36\x02\x04", 0), (b"\x36\x03\x03", 0), (RESTART, 1)):
        for i, byte in enumerate(message + bytes(5)):
            panel.ram[0x20003000 + i] = byte
        panel.call(0x08010438, 0x20003000)
        assert len(restarts) == want


# -- why stock shows the computer only a short pulse (EV-087) ----------------------------------

@pytest.mark.parametrize("routine,byte,modes", [(0x0801ADBA, 0x2000A46C, 0x20006455), (0x08019386, 0x2000A2CF, 0x20006455)],
                         ids=["wired", "radio"])
def test_stock_shortens_the_switch_in_the_main_chip(stock, routine, byte, modes):
    """Its three settings: 0 follows the switch, 1 changes over at each flick, 2 makes a short pulse."""
    for number in range(5):
        shown = {}
        for mode in (0, 1, 2):
            sim = ThumbSim(stock[0x48000:], BASE)
            sim.ram[modes + 2 * number] = mode
            shown[mode] = []
            for level in [1] * 40 + [0] * 5 + [1] * 5:
                sim.ram[byte] = level << number
                sim.call(routine)
                shown[mode].append(sim.ram[byte] >> number & 1)
        assert shown[0] == [1] * 40 + [0] * 5 + [1] * 5
        assert shown[1] == [1] * 45 + [0] * 5
        assert shown[2] == [1] * 22 + [0] * 23 + [1] * 5  # 21 to 23 ms in our recordings, at one message per ms
