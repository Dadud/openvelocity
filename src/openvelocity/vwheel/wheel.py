"""The whole wheel: our two programs on simulated chips, stand-ins for the rest, and a motor.

    panel program -- motor chip (stand-in) -- main program -- computer
                          |                    |        |
                    motor, supply, hands     radio    display

No device access. What each run could not show is in `World.missing` and `World.assumed`.
"""
from __future__ import annotations

from .ch32 import StockRim
from .ch58 import StockRadio
from .f103 import Chip
from .i2c import AUTHENTICATION, HEADPHONES, ConsoleChip, Headphones
from ..updater_sim import MOTOR, Loader
from .loader import BaseLoader
from .parts import SOFT_START, MotorChip, Port, Radio, Screen, Wire, join
from .n32 import StockMotor
from .pedals import PedalsChip
from .physics import Hands, Plant, ThreePhase
from .usb import Computer
from .world import MS, US, World

PLANT_STEP = 100 * US
MAIN_BUTTONS = {"VIEW": ("C", 4), "MENU": ("B", 0), "SHARE": ("C", 5), "GUIDE": ("A", 7),
                "POWER": ("A", 0), "SPARE": ("A", 1)}
PANEL_BUTTONS = {"T1": ("B", 14), "T2": ("B", 4), "T3": ("B", 5), "T4": ("B", 6), "T5": ("B", 7),
                 "B1": ("B", 13), "B2": ("B", 8), "B3": ("A", 15), "B4": ("B", 3)}


class Wheel:
    def __init__(self, panel: bytes, main: bytes, *, seed: int = 0, quantum: int = 20 * US, strict: bool = True,
                 plant: Plant | None = None, hands: Hands | None = None, forget_after: int | None = None,
                 link: dict | None = None, loader: Loader = Loader(), aligns_in: int = 1500 * MS, console_chip: bool = False,
                 motor_program: bytes | None = None, own_motor: bool = False, calibrated: bool = True,
                 radio_program: bytes | None = None, own_radio: bool = False, rim_program: bytes | None = None, own_rim: bool = False,
                 pedals_program: bytes | None = None, **chip):
        self.world = w = World(seed, quantum, strict)
        self.panel, self.main = Chip(w, "panel", panel, **chip), Chip(w, "main", main, **chip)
        self.radio: Radio | StockRadio = StockRadio(w, radio_program, own_radio) if radio_program else Radio(w)
        self.rim = StockRim(w, rim_program, self.radio, own_rim) if rim_program and isinstance(self.radio, StockRadio) else None
        self.pedals: PedalsChip | None = None    # our pedals program in place of the radio's stand-in for pedals
        if pedals_program and isinstance(self.radio, StockRadio):
            self.pedals = PedalsChip(w, pedals_program)
            self.radio.own_pedals = self.pedals
            self.pedals.usarts[0x40013800].sinks.append(Wire(w, self.radio.chip.uarts[0].receive))
            self.radio.chip.uarts[0].sinks.append(Wire(w, self.pedals.usarts[0x40013800].receive))
        self.screen = Screen(w)
        self.plant, self.hands = plant or (ThreePhase() if motor_program else Plant()), hands or Hands()
        self.motor: MotorChip | StockMotor       # the stand-in, or a real motor program on a simulated chip
        if motor_program:
            self.motor = StockMotor(w, motor_program, self.plant,
                                    lambda: self.hands.torque(self.plant.angle, self.plant.speed), own_motor)
            if calibrated:
                self.motor.calibrate()
        else:
            self.motor = MotorChip(w, forget_after=forget_after, aligns_in=aligns_in)
        self.computer = Computer(self.main)
        self.headphones = self.main.i2c.parts[HEADPHONES] = Headphones()
        self.main.sound.pace = lambda: bool(self.headphones.settings.get(6, 0) & 1)   # it leads, or it waits
        if console_chip:                   # stock insists on it, ours never asks
            self.main.i2c.parts[AUTHENTICATION] = ConsoleChip()
        self.held: set[str] = set()
        self.dial2 = 0
        self.lights: list[tuple[int, bytes]] = []
        usart = self.main.usarts
        if isinstance(self.motor, StockMotor):
            self.motor_wires = self.motor.connect(usart[0x40013800], self.panel.usarts[0x40004400], **(link or {}))
        else:
            self.motor_wires = join(usart[0x40013800], self.motor.main, **(link or {}))
            self.panel_wires = join(self.panel.usarts[0x40004400], self.motor.panel)
            self.motor.angle, self.motor.speed = (lambda: self.plant.angle), (lambda: self.plant.speed)
        if isinstance(self.radio, StockRadio):
            self.radio_wires = self.radio.connect(usart[0x40004800])
        else:
            self.radio_wires = join(usart[0x40004800], self.radio.port)
        self.screen_wires = join(usart[0x40004400], self.screen.port)
        self.main.pins, self.panel.pins = self._main_pin, self._panel_pin
        self.main.analog = lambda channel: 5 if "POWER" in self.held else 3000
        self.main.pin_changed = self._rails
        self.panel.lights = lambda widths, period: self.lights.append((w.time, decode_lights(widths, period)))
        self.loader = BaseLoader(self, loader)
        self.powered = False
        w.every(PLANT_STEP, self._move)
        self._count = 0

    # -- wiring -------------------------------------------------------------------------
    def _main_pin(self, port: str, pin: int) -> int | None:
        for name in self.held:
            if MAIN_BUTTONS.get(name) == (port, pin):
                return 0
        return None

    def _panel_pin(self, port: str, pin: int) -> int | None:
        if (port, pin) in (("A", 6), ("A", 7)):
            return (0, 1, 3, 2)[self.dial2 % 4] >> pin - 6 & 1
        for name in self.held:
            if PANEL_BUTTONS.get(name) == (port, pin):
                return int(name == "T1")
        return None

    def _rails(self) -> None:
        """The main chip switches the motor chip, radio and display on and off (inferred, part4-main)."""
        on = bool(self.main.alive and self.main.output("A", 8) and self.loader.whole(MOTOR))
        if on != self.motor.on:
            self.world.after(0, lambda: self._switch(on))

    def _switch(self, on: bool) -> None:
        if on != self.motor.on:
            self.motor.power(on)
            self.radio.on = self.screen.on = on

    def _move(self) -> None:
        if not self.powered:
            return
        peak = self.plant.numbers["peak_torque"]
        if isinstance(self.motor, StockMotor):
            self.motor.coast(PLANT_STEP)
        else:
            self.plant.step(PLANT_STEP / 1e12, self.motor.request * peak,
                            self.hands.torque(self.plant.angle, self.plant.speed), self.motor.on)
        self._count += 1
        if self._count % 10 == 0:
            self.plant.record()

    # -- what a person does ---------------------------------------------------------------
    def power(self, on: bool = True) -> Wheel:
        self.powered = on
        for chip in (self.panel, self.main):
            chip.power(on)
        if not on:
            self._switch(False)
        return self

    def start(self) -> Wheel:
        """Plug in, press the power button, and let go once the wheel is on."""
        self.power().run(50)
        self.held.add("POWER")
        self.until(lambda: self.motor.on, 5000)
        self.held.discard("POWER")
        return self

    def ready(self, limit_ms: int = 5000) -> bool:
        """Start, then wait until the wheel takes effects from a computer."""
        self.start()
        done = self.until(lambda: self.motor.aligned and self.computer.ready_at is not None, limit_ms)
        self.run(30)
        return done

    def full_force(self) -> Wheel:
        """Wait out the first 2 s after the center is found, when the motor chip gives a third of every force."""
        self.world.run(max(0, self.motor.aligned_at + SOFT_START + 10 * MS - self.world.now))
        return self

    def run(self, ms: float) -> Wheel:
        self.world.run(round(ms * MS))
        return self

    def until(self, done, limit_ms: int = 5000) -> bool:
        for _ in range(limit_ms):
            if done():
                return True
            self.run(1)
        return bool(done())

    def turn_dial(self, number: int, counts: int) -> None:
        if number == 2:
            for i in range(abs(counts)):
                self.world.after(300 * US * i, lambda: self._click(counts))
        else:
            self.panel.dials[{1: 0x40000000, 3: 0x40012C00}[number]] += counts

    def _click(self, counts: int) -> None:
        self.dial2 += 1 if counts > 0 else -1

    # -- what a game does -----------------------------------------------------------------
    def new_effect(self, kind: int = 1) -> int:
        self.computer.request(0x21, 9, 0x0305, bytes([5, kind, 0, 0]))
        answer = self.computer.request(0xA1, 1, 0x0306, length=5)
        self.until(lambda: answer)
        return answer[0][1]

    def send(self, *reports: bytes) -> Wheel:
        self.computer.outgoing += [bytes(r) for r in reports]
        return self

    def constant(self, slot: int, level: int) -> bytes:
        return bytes([5, slot]) + level.to_bytes(2, "little", signed=True)

    def start_constant(self, level: int = 0) -> int:
        slot = self.new_effect(1)
        self.send(bytes([1, slot, 1]) + (0x7FFF).to_bytes(2, "little") + bytes(4) + bytes([255, 1, 4, 64, 0]) + bytes(4),
                  self.constant(slot, level), bytes([10, slot, 1, 1]))
        return slot


def decode_lights(widths: bytes, period: int) -> bytes:
    """WS2812 colors, as red, green, blue per light. A bit that the lights could misread raises."""
    bits = []
    for width in widths:
        if not width:
            break
        high = width * period / 90 / 1e6   # us; 90 timer steps per bit
        if not (0.2 <= high <= 0.5 or 0.65 <= high <= 0.95):
            raise ValueError(f"light pulse of {high:.2f} us")
        bits.append(high > 0.6)
    raw = bytes(sum(b << 7 - i for i, b in enumerate(bits[n:n + 8])) for n in range(0, len(bits), 8))
    return b"".join(bytes([raw[i + 1], raw[i], raw[i + 2]]) for i in range(0, len(raw) - 2, 3))


__all__ = ["Hands", "Plant", "Port", "Wheel", "Wire"]
