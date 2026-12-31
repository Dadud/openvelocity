"""What is left of the wheel after each way an update can go wrong, for every guess about the loader.

    python -m openvelocity.vwheel.faults generated/openfw

Our compiled program and the stand-in loader decide each outcome; nothing here says what should
happen. An outcome says how the wheel can be saved, and `repaired` whether that then really worked.
"""
from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import sys

from ..thumb_sim import SimError
from ..updater_sim import FINISH_PACKET, MAIN, PANEL, Loader, boot_packet_block, safe_plan
from .f103 import ERASE
from .loader import NOTE, Updater
from .scenarios import Lab, package, starts
from .world import MS, Unmodelled

GOOD, AGAIN, BUTTONS, OPEN = "works", "update mode", "Menu and View", "open the wheel"
FAR = 1 << 30


@dataclass(frozen=True)
class Fault:
    name: str
    packets: Callable[[list[bytes]], list[bytes]] = lambda good: good   # what is sent instead
    stop: Callable[[list[bytes]], int] = lambda good: FAR               # nothing more after this packet
    late: float = 0.0                                                   # ms from that packet to the end
    cut: bool = True                                                    # the power goes then. If not, the computer does
    lose: int | None = None
    twice: bool = False                                                 # the same again during the repair


def _doubled(good: list[bytes]) -> list[bytes]:
    return [*good[:9], good[8], *good[9:]]


def _damaged(good: list[bytes]) -> list[bytes]:
    at = len(good) // 2
    return [*good[:at], good[at][:20] + bytes([good[at][20] ^ 4]) + good[at][21:], *good[at + 1:]]


def _program(image: bytes) -> list[bytes]:
    return [boot_packet_block(MAIN, i // 56, image[i:i + 56]) for i in range(0, len(image), 56)]


def _endless(good: list[bytes]) -> list[bytes]:
    """A whole program that starts and never gets anywhere. It can't check itself."""
    image = (0x20001000).to_bytes(4, "little") + (0x08010009).to_bytes(4, "little") + b"\xfe\xe7" * 8
    return [good[0], *_program(image), FINISH_PACKET]


def faults(panel: bytes) -> list[Fault]:
    return [
        Fault("no fault"),
        Fault("computer or its app stops halfway, or the cable comes out", stop=lambda good: len(good) // 2, cut=False),
        Fault("power cut during the erase", stop=lambda good: 0, late=20.5 * ERASE / MS),
        Fault("power cut in the first page's erase", stop=lambda good: 0, late=0.5 * ERASE / MS),
        Fault("power cut after the first block", stop=lambda good: 1, late=2),
        Fault("power cut halfway", stop=lambda good: len(good) // 2, late=1),
        Fault("power cut before the last block", stop=lambda good: len(good) - 3, late=2),
        Fault("power cut while finishing", stop=lambda good: len(good) - 1, late=10),
        Fault("power cut halfway, and again during the repair", stop=lambda good: len(good) // 2, late=1, twice=True),
        Fault("one of the first blocks lost, nobody notices", lose=9),
        Fault("a later block lost, nobody notices", lose=150),
        Fault("one block sent twice", packets=_doubled),
        Fault("one bit wrong in the file", packets=_damaged),
        Fault("only half a file", packets=lambda good: [*good[:len(good) // 2], FINISH_PACKET]),
        Fault("the panel's program sent to the main chip", packets=lambda good: [good[0], *_program(panel), FINISH_PACKET]),
        Fault("a whole program that hangs at once", packets=_endless),
    ]


def _starts(w) -> str:
    """A damaged program may also touch hardware we don't model. On a real wheel it could do anything."""
    try:
        return starts(w)
    except Unmodelled:
        return "dead"


def _send(w, fault: Fault, good: list[bytes]) -> None:
    last = fault.stop(good)
    update = Updater(w, fault.packets(good)[:last + 1], enter=False, lose=fault.lose)
    if last == FAR:
        w.until(lambda: update.result, 60_000)
        try:
            w.run(100)
        except (SimError, Unmodelled):
            pass  # it is damaged: what it does after a restart decides
    else:
        w.until(lambda: update.sent > last, 60_000)
        w.run(fault.late)


def try_out(lab: Lab, fault: Fault, guess: Loader) -> tuple[str, bool | None]:
    """How the wheel can be saved, and whether sending a good program then worked."""
    new = package(lab.panel, lab.main)
    good = safe_plan(new, new, (MAIN,))
    w = lab.wheel(loader=guess)
    w.main.flash[NOTE] = 1
    w.power().run(700)
    for _ in range(1 + fault.twice):
        _send(w, fault, good)
        if fault.cut:
            w.power(False).run(50)
            end = {"runs": GOOD, "update mode": AGAIN}.get(_starts(w))
        else:
            end = AGAIN if w.main.state == "loader" else None
        if end is None:
            w.power(False).run(50)
            w.held |= {"MENU", "VIEW"}
            _starts(w)
            w.held.clear()
            end = BUTTONS if w.main.state == "loader" else OPEN
        if end in (GOOD, OPEN):
            return end, None
        w.until(lambda: w.loader.visible, 2000)
    Updater(w, good, enter=False)
    w.until(lambda: w.main.state != "loader", 60_000)
    return end, (w.main.flash[0x10000:0x10000 + len(new.part(MAIN))] == new.part(MAIN) and _starts(w) == "runs"
                 and w.panel.flash[0x10000:0x10000 + len(new.part(PANEL))] == new.part(PANEL))


def _job(job: tuple[Lab, int, bool, bool]) -> tuple[str, bool | None]:
    lab, number, keeps_note, by_number = job
    return try_out(lab, faults(lab.panel)[number], Loader(keeps_note=keeps_note, by_number=by_number))


GUESSES = [(note, number) for note in (True, False) for number in (True, False)]


def matrix(lab: Lab, jobs: int | None = None) -> tuple[list[str], bool]:
    """A Markdown table, and whether every repair worked. Buttons that do nothing turn "Menu and View" into an opened wheel."""
    names = [fault.name for fault in faults(lab.panel)]
    lines = ["| What goes wrong | Note kept, by number | Note kept, by order | Note used up, by number | Note used up, by order |",
             "|---|---|---|---|---|"]
    fine = True
    with ProcessPoolExecutor(jobs) as pool:
        ends = iter(pool.map(_job, [(lab, i, *guess) for i in range(len(names)) for guess in GUESSES]))
        for name in names:
            row = [next(ends) for _ in GUESSES]
            fine &= all(repaired is not False for _, repaired in row)
            lines.append(f"| {name} | " + " | ".join(end + (", repair failed" if repaired is False else "") for end, repaired in row) + " |")
    return lines, fine


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    table, all_repaired = matrix(Lab((folder / "panel.bin").read_bytes(), (folder / "main.bin").read_bytes()))
    print("\n".join(table))
    print("\nSimulation only, with a guessed loader. Every repair worked." if all_repaired else "\nA repair failed.")
    raise SystemExit(not all_repaired)
