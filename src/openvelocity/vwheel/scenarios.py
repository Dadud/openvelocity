"""What happens to the whole wheel in situations that matter. Our programs run; nothing real is touched."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..thumb_sim import SimError
from ..updater_sim import MAIN, MOTOR, PANEL, RADIO, StockPackage, safe_plan, stock_plan
from ..settings import REPORT_ID, Profile, Settings
from . import motor_runs, pedals_runs, physics_runs, radio_runs, rim_runs, stock_runs
from .loader import CANDIDATES, NOTE, Updater, describe
from .physics import Hands, Plant
from .verdict import BLOCKED, Result, judge
from .wheel import MS, US, Wheel

FEATURE = 0x0300 | REPORT_ID


@dataclass
class Lab:
    """The two programs, and settings every scenario shares."""
    panel: bytes
    main: bytes
    seed: int = 0
    quantum: int = 20 * US
    options: dict = field(default_factory=dict)
    ran: dict[str, set] | None = None   # collects the steps of both programs, for `coverage`
    stock: bytes | None = None      # the owner's private stock base file
    rim: bytes | None = None        # and rim file
    radio: bytes | None = None      # our radio program, if a RISC-V compiler was there to build it
    own_rim: bytes | None = None    # and our rim program
    pedals: bytes | None = None     # the owner's private stock pedals file
    own_pedals: bytes | None = None # and our pedals program
    own_motor: bytes | None = None  # our motor program, for simulation only

    def wheel(self, **more) -> Wheel:
        given = {"aligns_in": 100 * MS, "hands": Hands(40.0, 1.0), "seed": self.seed, "quantum": self.quantum,
                 **self.options, **more}
        w = Wheel(self.panel, self.main, **given)
        if self.ran is not None:
            for chip in (w.panel, w.main):
                chip.cpu.trace(self.ran.setdefault(chip.name, set()))
        return w


def set_strength(w: Wheel, percent: int, spring: int = 0, damper: int = 0) -> None:
    """Force at `percent`, and everything that would add to it off unless asked. Waits until all of it is there."""
    settings = Settings().with_profile(0, force=percent, spring=spring, damper=damper)
    answer = w.computer.request(0x21, 9, FEATURE, bytes([REPORT_ID]) + settings.encode())
    w.until(lambda: answer)
    w.until(lambda: w.motor.settings is not None and (w.motor.settings[7], w.motor.settings[9],
                                                         w.motor.settings[10]) == (percent, damper, spring), 2500)
    w.full_force()


def start_up(lab: Lab) -> Result:
    """Power button, position search, USB, display."""
    w = lab.wheel()
    ready = w.ready()
    shown = w.until(lambda: w.screen.page != 0, 1500)
    held = ready and shown and not w.computer.errors and not w.main.lost_ticks
    return judge("start-up", "logic", held, "The wheel starts, a computer accepts it, and the display shows a page.", w.world,
                 measured={"ready after ms": (w.computer.ready_at or 0) // MS, "display page": w.screen.page,
                           "USB errors": len(w.computer.errors), "longest main loop pass us": w.main.longest // US,
                           "main busy percent": round(100 * w.main.worked / w.main.t, 1)},
                 limits={"main loop pass us": 1000})


def controls(lab: Lab) -> Result:
    """A panel button on its way through three chips to the computer."""
    w = lab.wheel()
    w.ready()
    delays = []
    for i in range(4):
        w.run(30 + 1.7 * i)
        w.held.add("B1")
        since, seen = w.world.now, len(w.computer.reports)
        w.until(lambda: any(r[1][19] >> 1 & 1 for r in w.computer.reports[seen:]), 100)
        delays.append(next((t - since for t, r in w.computer.reports[seen:] if r[19] >> 1 & 1), 100 * MS) / MS)
        w.held.discard("B1")
    return judge("panel button to computer", "timing", max(delays) < 20,
                 "A press on the panel reaches the computer through the motor chip and the main chip.", w.world,
                 measured={"slowest ms": round(max(delays), 1), "fastest ms": round(min(delays), 1)}, limits={"ms": 20})


def force_delay(lab: Lab) -> Result:
    """From the game's report to the force the motor chip asks for."""
    w = lab.wheel()
    w.ready()
    set_strength(w, 100 if lab.options.get("full") else 25)
    share = w.motor.settings[7] / 100
    slot, delays = w.start_constant(0), []
    w.run(60)
    for i in range(6):
        w.run(23 + 1.3 * i)
        level = 8000 if i % 2 == 0 else -8000
        since = w.world.now
        w.send(w.constant(slot, level))
        for _ in range(400):
            w.run(0.25)
            if w.motor.request * level > 0 and abs(w.motor.request) > 0.7 * 0.8 * share:
                break
        delays.append((w.world.now - since) / MS)
    return judge("game force to motor request", "timing", max(delays) < 30,
                 "A new force from the game is asked of the motor.", w.world, assumes=("A-34",),
                 measured={"slowest ms": round(max(delays), 1), "fastest ms": round(min(delays), 1)}, limits={"ms": 30})


def unplugged(lab: Lab) -> Result:
    """The USB cable comes out under force."""
    w = lab.wheel()
    w.ready()
    set_strength(w, 25)
    w.start_constant(10000)
    w.run(80)
    before, since = w.motor.request, w.world.now
    w.computer.plugged = False
    gone = w.until(lambda: abs(w.motor.request) < 0.001, 500)
    return judge("USB cable out", "logic", gone and before > 0.2, "All game force ends when the computer goes away.", w.world,
                 measured={"force before": round(before, 3), "gone after ms": (w.world.now - since) // MS}, limits={"ms": 500})


def stuck(lab: Lab, forget_after: int | None = None) -> Result:
    """Our main program stops dead under force. Only the watchdog is left."""
    w = lab.wheel(forget_after=forget_after)
    w.ready()
    set_strength(w, 25)
    w.start_constant(10000)
    w.run(80)
    before, since = w.motor.request, w.world.now
    w.main.hang()
    gone = w.until(lambda: abs(w.motor.request) < 0.001, 3000)
    silent = "keeps the last force" if forget_after is None else f"drops the force after {forget_after // MS} ms"
    return judge(f"main program stuck, motor chip {silent}", "recovery", gone and before > 0.2 and w.world.now - since < 300 * MS,
                 "The force ends at the latest when the watchdog restarts the main chip.", w.world, assumes=("A-36",),
                 measured={"force before": round(before, 3), "force held for ms": (w.world.now - since) // MS,
                           "restarts": len(w.main.resets) - 1}, limits={"ms": 300})


def noisy_link(lab: Lab, flip: float = 0.01) -> Result:
    """Bits flip between the main and motor chips."""
    w = lab.wheel()
    w.ready()
    slot = w.start_constant(0)
    w.run(60)
    w.motor_wires[0].flip = w.motor_wires[1].flip = flip
    allowed, wrong = {0}, set()
    for i in range(200):               # enough that some flips land in a force; 40 left it to luck
        level = 1000 + 40 * i
        allowed.add(level)
        w.send(w.constant(slot, level)).run(12)
        got = w.motor.effects.get(slot, {}).get("constant")
        if got is not None and got not in allowed:
            wrong.add(got)
    flips = sum(wire.flipped for wire in w.motor_wires)
    return judge("noise on the motor link", "recovery", None if not flips else not wrong,
                 "Every force the motor chip takes is one the game sent. Stock's force message has no check sum, "
                 "so a flipped bit in one can't be noticed.", w.world,
                 measured={"flipped bytes": flips, "wrong forces taken": len(wrong)}, limits={"chance per byte": flip})


def power_cut(lab: Lab, cuts: int = 1) -> Result:
    """The plug comes out while settings are being saved. Another seed is another moment."""
    old, new = Settings(), Settings().with_profile(0, rotation=540)
    results = []
    for i in range(cuts):
        w = lab.wheel(seed=lab.seed + i)
        w.ready()
        first = bytes(w.main.flash[0x3E000:0x3F000])
        w.world.quantum = 200 * US   # the wheel waits two seconds before it saves
        w.computer.request(0x21, 9, FEATURE, bytes([REPORT_ID]) + new.encode())
        w.until(lambda: bytes(w.main.flash[0x3E000:0x3F000]) != first, 4000)
        w.world.quantum = lab.quantum
        w.run(w.world.rng.uniform(0, 70))
        w.power(False).run(20)
        w.ready()
        answer = w.computer.request(0xA1, 1, FEATURE, length=113)
        w.until(lambda: answer)
        results.append(bytes(answer[0] or b"")[1:])
    good = all(r in (old.encode(), new.encode()) for r in results)
    return judge("power cut while saving", "recovery", good, "After a cut the wheel has the old or the new settings, never a mix.",
                 w.world, measured={"cuts": cuts, "kept the new settings": results.count(new.encode())}, limits={})


def version_text(w: Wheel) -> str:
    """The word our program puts where stock shows its version."""
    cells = b"".join(w.screen.values.get(at, 0xFFFF).to_bytes(2, "big") for at in range(0x130D, 0x1311))
    return cells.replace(b"\xff", b"").decode("latin-1")


def no_crystal(lab: Lab) -> Result:
    w = lab.wheel(crystal=False)
    w.start()
    w.until(lambda: w.motor.aligned and w.motor.settings is not None, 1000)
    w.until(lambda: version_text(w) == "NO USB", 1500)
    held = w.motor.settings is not None and w.computer.ready_at is None and not w.motor.main.wrong_speed
    return judge("dead crystal", "logic", held and version_text(w) == "NO USB",
                 "Both programs still talk to the other chips, without USB, and the dash says so.", w.world,
                 measured={"dash": version_text(w)})


def end_stop(lab: Lab) -> Result:
    """Nobody holds the wheel while a force pushes it into the end of its rotation."""
    plant = Plant()
    w = lab.wheel(plant=plant, hands=Hands())
    w.ready()
    edge = 450 / 57.29578
    plant.angle = edge - 0.3
    w.start_constant(10000)
    w.run(900)
    angles = [s.angle - edge for s in plant.samples[-300:]]
    return judge("hands off into the end stop", "physics", None,
                 "One possible wheel with likely numbers. The motor chip's own end stop is not modelled.", w.world,
                 assumes=("A-10",),
                 measured={"furthest past the end, degrees": round(max(s.angle - edge for s in plant.samples) * 57.3, 1),
                           "swing in the last 300 ms, degrees": round((max(angles) - min(angles)) * 57.3, 1),
                           "force setting percent": w.motor.settings[7]})


def quantum(lab: Lab) -> Result:
    """Is the answer the same when the chips are kept closer together in time?"""
    def play(step: int) -> tuple:
        w = Lab(lab.panel, lab.main, lab.seed, step, lab.options).wheel()
        w.ready()
        slot = w.start_constant(5000)
        w.held.add("B2")
        w.run(60)
        return w.motor.effects[slot]["constant"], w.computer.reports[-1][1], w.motor.settings[4:6], w.main.lost_ticks
    held = play(20 * US) == play(4 * US)
    return judge("a finer clock gives the same answer", "timing", held, "Results don't come from how the simulation takes turns.")


def package(panel: bytes, main: bytes) -> StockPackage:
    """A base file with our programs. The motor and radio parts are filler that nothing runs."""
    filler = bytes((i * 13 + 5) % 255 for i in range(0x48000))
    return StockPackage(filler[:0x39000] + panel.ljust(0x9000, b"\xff") + filler[0x42000:] + main)


def starts(w: Wheel, limit_ms: int = 4000) -> str:
    """Press the power button and see: "runs", "update mode" or "dead".

    A damaged program often spins. A good start takes under 2 million instructions (stock: 20 million),
    so three times that without a result counts as dead: a watchdog restart would find the same damage.
    """
    first, enough = w.main.cpu.steps, 90_000_000 if w.main.extras else 6_000_000
    done = lambda: w.main.state == "loader" or w.computer.ready_at is not None or w.main.cpu.steps - first > enough
    try:
        w.power().run(50)
        w.held.add("POWER")
        w.until(lambda: w.motor.on or done(), 5000)
        w.held.discard("POWER")
        w.until(done, limit_ms)
    except SimError:  # the program ran into something that isn't a program
        return "dead"
    return "update mode" if w.main.state == "loader" else "runs" if w.computer.ready_at is not None else "dead"


def full_update(lab: Lab) -> Result:
    """All four chips, with the stock Tuner's packets and waits, from a running wheel to a running wheel."""
    w = lab.wheel()
    w.ready()
    new = package(lab.panel, lab.main)
    for tag in (RADIO, MOTOR):
        w.loader.good[tag].add(new.part(tag))
    update = Updater(w, stock_plan(new))
    w.until(lambda: update.result, 60_000)
    since = w.world.now
    w.run(200)
    held = (update.result == "finished" and starts(w) == "runs" and w.until(lambda: w.motor.aligned, 1000)
            and not w.loader.refused
            and all(chip.flash[0x10000:0x10000 + len(new.part(tag))] == new.part(tag)
                    for chip, tag in ((w.panel, PANEL), (w.main, MAIN))))
    return judge("the whole wheel updated over USB", "recovery", held,
                 "Every byte arrives and the wheel works afterwards. The loader is a stand-in.", w.world,
                 measured={"packets": update.sent, "seconds": round(since / 1e12, 1)})


def interrupted(lab: Lab, back_to_stock: bool = False, cuts: int = 4) -> Result:
    """The power goes at some moment of an update, for everything the loader may do."""
    name = "power cut while " + ("putting stock back" if back_to_stock else "installing our program")
    if back_to_stock and lab.stock is None:
        result = judge(name, "recovery", None, "Needs the owner's stock base file.")
        result.status = BLOCKED
        return result
    new = StockPackage(lab.stock) if lab.stock and back_to_stock else package(lab.panel, lab.main)
    packets = safe_plan(new, new, (MAIN,))
    ends: dict[str, dict[str, int]] = {}
    world = None
    for guess in CANDIDATES:
        if not guess.replies:
            continue  # makes no difference to a sender that doesn't listen
        found = ends.setdefault(describe(guess).rsplit(",", 1)[0], {})
        for i in range(cuts):
            w = lab.wheel(loader=guess, seed=lab.seed + i)
            world = w.world
            w.main.flash[NOTE] = 1
            w.power().run(700)
            update = Updater(w, packets, enter=False)
            # one cut in the erase, one early in the program, the others anywhere in it
            packet = (0, 3)[i] if i < 2 else w.world.rng.randrange(1, len(packets) - 1)
            w.until(lambda: update.sent > packet, 60_000)
            w.run(w.world.rng.uniform(0, 1 if packet else 2400))
            assert not update.result
            w.power(False).run(50)
            end = starts(w)
            if end == "dead":
                w.power(False).run(50)
                w.held.add("VIEW")
                starts(w)
                end = "hold View" if w.main.state == "loader" else "open the wheel"
            found[end] = found.get(end, 0) + 1
    good = {"update mode", "runs"}
    agree = all(set(found) <= good for found in ends.values())
    return judge(name, "recovery", True if agree else None,
                 "Every candidate for the missing loader code leaves a wheel that can be updated again." if agree else
                 "Depends on what the missing loader code does.", world,
                 measured={guess: ", ".join(f"{n} {end}" for end, n in sorted(found.items())) for guess, found in ends.items()})


SCENARIOS: dict[str, Callable[[Lab], Result]] = {
    "start": start_up, "controls": controls, "delay": force_delay, "unplug": unplugged, "stuck": stuck,
    "stuck-forgetful": lambda lab: stuck(lab, 100 * MS), "noise": noisy_link, "power-cut": power_cut,
    "no-crystal": no_crystal, "end-stop": end_stop, "clock": quantum,
    "update": full_update, "update-cut": interrupted, "stock-back-cut": lambda lab: interrupted(lab, True),
    **radio_runs.RUNS, **rim_runs.RUNS, **pedals_runs.RUNS, **motor_runs.RUNS, **stock_runs.RUNS,
    "wall": lambda lab: physics_runs.shut_off(lab.seed),
    "wall-half": lambda lab: physics_runs.shut_off(lab.seed, strength=0.5),
    "wall-ramp": lambda lab: physics_runs.shut_off(lab.seed, ramp=0.05),
}
