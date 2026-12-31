"""A person, a game and four flaky links doing random things to the simulated wheel.

A run is a list of plain steps, made from a seed. After every step the things that must always hold are
checked. When one doesn't, `shrink` looks for the shortest list that still fails, and prints it ready to be
saved in tests/monkey_found/, where it is played on every run from then on.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import random
import subprocess
import traceback

from openvelocity import settings as fmt
from openvelocity.settings import CONTROLS, Bind, ScreenJobs, Settings, SettingsError, Way, Ways
from test_main_firmware import (DISPLAY_RX, GPIOA, LOG, MOTOR_RX, RADIO_RX, SAVED, Board, Restarted, bits, find_tool,
                                motor_status, radio_frame, rim_block)
from test_main_force import ACK, Motor, constant, operation, set_effect
from test_main_menu import Panel

Step = list  # [what, *plain values], so a run can be saved as JSON
LINKS = {"motor": MOTOR_RX, "radio": RADIO_RX, "display": DISPLAY_RX}
STACK_TOP = 0x2000F800
MOST_STACK = 1024  # test_firmware_checks.py holds the calculated worst case to this too


class Broken(AssertionError):
    """Something that must always hold didn't."""


def need(fine: object, what: str) -> None:
    if not fine:
        raise Broken(what)


class Monkey:
    def __init__(self, image: bytes):
        self.b = Board(image).start().connect()
        self.motor, self.panel = Motor(), Panel()
        self.rim, self.clicks, self.switches = bytes(3), [0, 0], 0
        self.position = 0
        self.quiet: dict[str, int] = {}  # links that say nothing, and for how much longer
        self.asleep = False
        self.away = 0  # milliseconds without a computer
        self.fed = 0, self.b.ticks
        self.allowed = [self.stored()]
        self.run(120)  # the motor chip takes effects from here on

    # -- the world around the wheel ---------------------------------------------------
    def stored(self) -> Settings:
        at = self.b.symbols["settings"]
        return fmt.decode(bytes(self.b.sim.ram.get(at + i, 0) for i in range(fmt.SIZE)))

    def run(self, ms: int) -> None:
        b = self.b
        for i in range(ms):
            if i % 5 == 0:
                if "motor" not in self.quiet:
                    panel = self.switches.to_bytes(2, "little") + bytes(3)
                    b.serial(MOTOR_RX, motor_status(self.position, panel=panel))
                if "radio" not in self.quiet:
                    b.serial(RADIO_RX, radio_frame(rim_block(self.rim, self.clicks)))
                    self.clicks = [0, 0]
            b.run(1)
            if b.kicks > self.fed[0]:
                self.fed = b.kicks, b.ticks
            need(b.ticks - self.fed[1] <= 20, "the watchdog wasn't fed for 20 ms")  # it bites after 1600
            self.away = self.away + 1 if self.asleep else 0
            for _, frame in b.sent:
                self.to_motor(frame)
            b.sent.clear()
            for _, frame in b.written:
                answer = self.panel.take(frame)
                if "display" not in self.quiet:
                    b.serial(DISPLAY_RX, answer)
            b.written.clear()
            b.packet(1) if not self.asleep else None
            self.quiet = {link: left - 1 for link, left in self.quiet.items() if left > 1}

    def to_motor(self, frame: bytes) -> None:
        if frame[0] == 0x1E:
            if "motor" not in self.quiet:
                self.motor.take(frame)
                self.b.serial(MOTOR_RX, ACK)
        elif frame[:2] == b"\x45\x01":
            now = self.stored()
            self.allowed = [self.allowed[-1], now]
            profiles = [s.profiles[s.active] for s in self.allowed]
            for at, name in ((7, "force"), (9, "damper"), (10, "spring")):
                most = 0 if self.away > 60 else max(getattr(p, name) for p in profiles)
                need(frame[at] <= most, f"{name} is {frame[at]}, but at most {most} is allowed")

    # -- steps --------------------------------------------------------------------------
    def step(self, step: Step) -> None:
        what, *v = step
        b = self.b
        awake = not self.asleep
        if what == "hold":
            self.rim = v[0].to_bytes(3, "little")
            self.run(v[1])
        elif what == "wait":  # skip to just before every press in progress counts as a long one
            for name, count in (("binds", fmt.BINDS), ("openers", 2)):
                for at in range(b.symbols[name], b.symbols[name] + 8 * count, 8):
                    if b.word(at) >> 16 & 255 == 1:
                        b.poke(at, b.word(at) & ~0xFFFF | 490)
            self.run(15)
        elif what == "turn":
            self.clicks = [v[0], v[1]]
            self.run(8)
        elif what == "base":
            b.held = set(v[0])
            self.run(v[1])
        elif what == "switches":
            self.switches = v[0]
            self.run(v[1])
        elif what == "steer":
            self.position = v[0]
            self.run(6)
        elif what == "quiet":
            self.quiet[v[0]] = v[1]
            self.run(5)
        elif what == "noise":
            b.serial(LINKS[v[0]], bytes.fromhex(v[1]))
            self.run(3)
        elif what == "sleep" and awake:
            b.istr |= 0x800
            self.asleep = True
            self.run(v[0])
        elif what == "wake" and self.asleep:
            b.istr |= 0x1000
            self.asleep = False
            self.run(5)
        elif what == "plug" and awake:
            b.connect()
        elif what == "report" and awake:
            self.game_sends(bytes.fromhex(v[0]))
        elif what == "create" and awake:
            need(b.request(0x21, 9, 0x0305, 0, 4, bytes([5, v[0], 0, 0])) == b"", "a new effect was refused")
            answer = b.request(0xA1, 1, 0x0306, 0, 5)
            need(answer and answer[1] <= 13 and (answer[1] != 0) == (answer[2] == 1), "a wrong answer about a new effect")
        elif what == "ask" and awake:
            b.offer(0, bytes.fromhex(v[0]), True)
            b.run(1)
            b.packet(0)
            b.run(1)
        elif what == "settings" and awake:
            data = bytes.fromhex(v[0])
            try:
                want = fmt.decode(data)
            except SettingsError:
                want = None
            took = b.request(0x21, 9, 0x034F, 0, 1 + len(data), b"\x4f" + data) == b""
            need(took == (want is not None), f"settings were {'taken' if took else 'refused'}, unlike in the app")
            need(not took or self.stored() == want, "the settings didn't arrive as sent")
            self.run(3)
        self.check()

    def game_sends(self, report: bytes) -> None:
        for _ in range(200):  # a full queue makes the computer wait, but never for good
            if self.b.ep[1] >> 12 & 3 == 3 and not self.b.ep[1] & 0x8080:
                self.b.offer(1, report)
                break
            self.run(1)
        else:
            need("motor" in self.quiet, "the wheel stopped taking messages from the game")
        self.run(1)

    # -- what must always hold ----------------------------------------------------------
    def check(self) -> None:
        b = self.b
        need(set(b.erased) <= set(LOG), f"erased {[hex(p) for p in b.erased if p not in LOG]}")
        need(b.level(GPIOA, 8) and b.level(GPIOA, 4), "the wheel switched something off")
        need(not b.direct, "told the other chips to go into the loader")
        self.stored()  # still settings the app understands
        if self.away > 100 and "motor" not in self.quiet:
            need(not self.motor.playing(), "an effect plays on without a computer")
        if not self.asleep:
            report = b.report()
            need(report[15] <= 8, f"the hat points at {report[15]}")

    def finish(self) -> None:
        """Let go of everything: nothing sticks, force is over, and the way back to the loader still works."""
        self.quiet.clear()
        self.rim, self.switches, self.b.held = bytes(3), 0, set()
        if self.asleep:
            self.step(["wake"])
        self.b.connect()
        self.run(20)
        self.game_sends(b"\x0c\x04")
        self.run(60)
        for _ in range(60):  # a dial's queue of key presses can take a second
            left = bits(self.b.report())
            media = self.b.request(0xA1, 1, 0x014E, 0, 2)[1]
            if not left and not media:
                break
            self.run(20)
        need(not left and not media, f"still pressed: buttons {sorted(left)}, media keys {media}")
        need(self.motor.playing() == set(), "an effect still plays")
        self.step(["create", 1])  # and a game can start afresh
        for report in (set_effect(1), constant(1, 1234), operation(1)):
            self.game_sends(report)
        self.run(80)
        need(self.motor.playing() == {1} and self.motor.level(1) == 1234, "a new effect doesn't play")
        lowest = min(a for a in self.b.sim.ram if self.b.symbols["_bss_end"] <= a < STACK_TOP)
        need(STACK_TOP - lowest <= MOST_STACK, f"used {STACK_TOP - lowest} bytes of stack")
        try:
            self.b.offer(1, b"\x67\x64" + bytes(62))
            self.b.until(lambda: False, 2_000_000)
        except Restarted:
            pass
        need(self.b.page[0] == 1 and self.b.erased[-1] == SAVED and bytes(self.b.direct) == b"\x36\x02\x03",
             "the way back to the loader is gone")


# -- making and playing runs ----------------------------------------------------------------


NAMES = [n for n in CONTROLS if n != "none"]
OWN = {"view": "VIEW", "menu": "MENU", "share": "SHARE", "guide": "GUIDE"}


def some_settings(rng: random.Random) -> tuple[bytes, list[str]]:
    """Mostly allowed, sometimes damaged. Also returns the controls that matter in them."""
    while True:
        jobs = ScreenJobs(accept=rng.choice(NAMES), back=rng.choice(NAMES)) if rng.random() < 0.3 else ScreenJobs()
        ways = Ways(Way(rng.choice(["select", "select", "y", "none"]), jobs), Way(rng.choice(["none", "x", "select"])),
                    Way(rng.choice(["none", "none", "t1", "t2"])))
        binds = tuple(Bind(c, rng.choice(["none", "usual", "button_101", "mute", "volume_up", "button_1"]),
                           rng.choice(["none", "none", "button_102", "play_pause"]))
                      for c in rng.sample(NAMES, rng.randrange(1, 6)))
        try:
            data = bytearray(Settings(active=rng.randrange(4), brightness=rng.randrange(10, 101),
                                      power_tap=rng.choice(["none", "mute"]), ways=ways, binds=binds)
                             .with_profile(rng.randrange(4), force=rng.randrange(101), spring=rng.randrange(101),
                                           rotation=rng.randrange(90, 2601)).encode())
        except SettingsError:
            continue
        if rng.random() < 0.3:
            data[rng.randrange(len(data))] = rng.randrange(256)
        openers = [w.opener for w in (ways.long, ways.double, ways.toggle) if w.opener != "none"]
        return bytes(data), [b.control for b in binds] + openers


def use(control: str, rng: random.Random) -> list[Step]:
    """Press a control for a short or a long while, then usually let go of it."""
    number, ms = CONTROLS[control], rng.choice((12, 25))
    long: list[Step] = rng.choice(([], [["wait"]]))
    if control in OWN:
        return [["base", [OWN[control]], ms], *long, ["base", [], 12]]
    if 21 <= number <= 24:
        return [["turn", *{21: (0, -2), 22: (0, 2), 23: (-2, 0), 24: (2, 0)}[number]]]
    if 25 <= number <= 33:
        return [["switches", 1 << number - 25, ms], ["switches", 0, 12]]
    return [["hold", 1 << (number - 1 if number <= 16 else number + 3), ms], *long] + ([["hold", 0, 12]] if rng.random() < 0.8 else [])


def some_report(rng: random.Random) -> bytes:
    """What a game sends: mostly sensible and about the first effects, sometimes nonsense."""
    slot = rng.choice((1, 1, 1, 2, 2, 3, 0, 13, 14, 255))
    data = rng.choice((
        set_effect(slot, rng.choice((1, 1, 4, 8, 0, 11, 12)), rng.randrange(0x8000), rng.randrange(256)),
        constant(slot, rng.randrange(-10000, 10001)), operation(slot, rng.choice((1, 1, 1, 2, 3, 0, 4)), rng.randrange(256)),
        bytes([3, slot, rng.choice((0, 1, 1, 2))]) + rng.randbytes(12),
        bytes([12, rng.randrange(8)]), bytes([13, rng.randrange(256)]), bytes([11, slot]),
        bytes([rng.randrange(16)]) + rng.randbytes(rng.randrange(40))))
    return b"\x68" + data[1:] if data[:2] == b"\x67\x64" else data


def play_effect(rng: random.Random) -> list[Step]:
    """A game that does it right, and sometimes a computer that falls asleep in the middle."""
    slot = rng.choice((1, 1, 2))
    reports = [set_effect(slot, rng.choice((1, 4, 8)), 0x7FFF), constant(slot, 5000),
               bytes([3, slot, rng.choice((0, 1))]) + rng.randbytes(12), operation(slot)]
    steps: list[Step] = [["create", 1], *(["report", report.hex()] for report in reports)]
    return steps + ([["sleep", 130], ["wake"]] if rng.random() < 0.4 else [])


def make(seed: int, length: int) -> list[Step]:
    rng = random.Random(seed)
    data, matter = some_settings(rng)
    steps = [["settings", data.hex()], *(["create", 1 + i] for i in range(rng.randrange(4)))]
    pads = [0x100000 << i for i in range(4)]
    pads += [a | b for a, b in zip(pads, pads[1:] + pads[:1])]  # and between two directions
    odds = {"use": 20, "game": 5, "hold": 16, "turn": 5, "base": 4, "switches": 3, "steer": 5, "quiet": 3, "noise": 4, "sleep": 3,
            "wake": 6, "plug": 1, "report": 14, "create": 3, "ask": 3, "settings": 3}
    while len(steps) < length:
        kind = rng.choices(list(odds), odds.values())[0]
        step: Step = [kind]
        if kind == "use":
            steps += use(rng.choice(matter), rng)
            continue
        if kind == "game":
            steps += play_effect(rng)
            continue
        if kind == "hold":
            step += [rng.choice((0, 0, 0x80, 1, 2, *pads, rng.getrandbits(24), 1 << rng.randrange(24))), rng.choice((6, 12, 25))]
        elif kind == "turn":
            step += [rng.randrange(-3, 4), rng.randrange(-3, 4)]
        elif kind == "base":
            step += [sorted(rng.sample([*OWN.values(), "POWER", "SPARE"], rng.randrange(4))), rng.choice((5, 30))]
        elif kind == "switches":
            step += [rng.getrandbits(9), rng.choice((5, 30))]
        elif kind == "steer":
            step += [rng.choice((0, rng.randrange(-200_000, 200_000), rng.choice((-1, 1)) * (2**31 - 1)))]
        elif kind == "quiet":
            step += [rng.choice(sorted(LINKS)), rng.choice((20, 200, 700))]
        elif kind == "noise":
            step += [rng.choice(sorted(LINKS)), rng.randbytes(rng.randrange(1, 60)).hex()]
        elif kind == "sleep":
            step += [rng.choice((3, 130))]
        elif kind == "report":
            step += [some_report(rng).hex()]
        elif kind == "create":
            step += [rng.randrange(14)]
        elif kind == "ask":
            step += [bytes([rng.randrange(256), rng.choice((0, 1, 3, 6, 8, 10, 11, 12)), *rng.randbytes(6)]).hex()]
        elif kind == "settings":
            data, matter = some_settings(rng)
            step += [data.hex()]
        steps.append(step)
    return steps[:length]


def symbols(elf: Path) -> dict[str, int]:
    names = subprocess.run([find_tool("arm-none-eabi-nm"), str(elf)], capture_output=True, text=True, check=True).stdout
    return {line.split()[2]: int(line.split()[0], 16) for line in names.splitlines()}


def play(image: bytes, steps: list[Step]) -> tuple[str, int] | None:
    """None if all went well, otherwise what broke and after how many steps."""
    done, monkey = 0, None
    try:
        monkey = Monkey(image)
        for step in steps:
            done += 1
            monkey.step(step)
        monkey.finish()
    except Restarted:
        return "the wheel restarted by itself", done
    except (AssertionError, RuntimeError, SettingsError) as e:
        where = traceback.extract_tb(e.__traceback__)[-1]
        return (str(e).splitlines() or [f"{where.line} ({where.name})"])[0], done
    return None


def shrink(steps: list[Step], fails: Callable[[list[Step]], bool], tries: int = 200) -> list[Step]:
    """Leave out as many steps as possible, big pieces first, while it keeps failing."""
    size = len(steps) // 2
    while size and tries > 0:
        at = 0
        while at < len(steps) and tries > 0:
            shorter = steps[:at] + steps[at + size:]
            tries -= 1
            if fails(shorter):
                steps = shorter
            else:
                at += size
        size //= 2
    return steps
