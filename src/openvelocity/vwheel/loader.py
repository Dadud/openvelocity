"""Update mode on the virtual wheel: a stand-in for the base loader, and a computer that updates it.

The first 5.6 KB of the real loader is missing, and it holds everything that matters here. So this
is a guess written from behavior, not a copy: `updater_sim.Loader` lists what we can't know, and
`CANDIDATES` holds every combination. A result that differs between them is no result.

What all candidates share, and why: they obey the note at least once, because that is how stock
enters update mode (EV-164); they know the Tuner's packets (EV-148, EV-149); they start whatever
isn't blank, as the pedals loader does (EV-152, A-20, A-22).
View is looked at when the chip gets power. On the wheel that was when USB was plugged in (EV-324); the
simulation has one power switch for adapter and USB together.
Simulated wheel only. There is no transport here to a real one.
"""
from __future__ import annotations

from collections.abc import Callable, Generator, Iterable
from itertools import product
from typing import TYPE_CHECKING

from ..updater_sim import (BLOCK_DATA, ENTER_BOOT_PACKET, ERASED, FINISH_PACKET, MAIN, MOTOR, PANEL, RADIO, REFUSED, SLOTS, Loader,
                           answer, unfilled)
from .f103 import ERASE, PAGE, PROGRAM, Chip
from .world import MS

if TYPE_CHECKING:
    from .wheel import Wheel

CANDIDATES = tuple(Loader(*choice) for choice in product((True, False), repeat=4))
NOTE, NOTE_SIZE = 0x39000, 200        # the page the main program leaves its note in (EV-177)
APPEARS = 600 * MS                    # until the computer has found it. A guess; the Tuner allows a minute


def describe(guess: Loader) -> str:
    return ", ".join((f"note {'kept' if guess.keeps_note else 'used up'}",
                      f"View {'works' if guess.buttons else 'does nothing'} on a damaged wheel",
                      f"blocks by {'number' if guess.by_number else 'order'}",
                      "answers" if guess.replies else "silent"))


class BaseLoader:
    """Runs in place of the main chip's program whenever that chip is in its loader."""

    def __init__(self, wheel: Wheel, guess: Loader = Loader()):
        self.wheel, self.guess, self.world, self.chip = wheel, guess, wheel.world, wheel.main
        self.others = {RADIO: bytearray(), MOTOR: bytearray()}  # chips we only store. Empty: as it left the factory
        self.good: dict[int, set[bytes]] = {RADIO: set(), MOTOR: set()}  # complete programs for them
        self.answers: list[bytes] = []
        self.refused: list[str] = []
        self.visible = self.busy = False
        self.staying = False
        self.chip.loader = self.decide
        panel = wheel.panel
        panel.loader = lambda: self.staying or panel.flash[0x10000:0x10004] == b"\xff" * 4

    # -- at every start of the main chip ----------------------------------------------------
    def decide(self) -> bool:
        """Stay in the loader?"""
        self.world.assumed.update({"A-20", "A-22"})
        self.visible = self.busy = False
        noted = self.chip.flash[NOTE] == 1
        pressed = "VIEW" in self.wheel.held     # on a PC (EV-324). For an Xbox it is Menu, which we leave out
        if pressed:
            self.world.assumed.add("A-23")
        blank = self.chip.flash[0x10000:0x10004] == b"\xff" * 4
        if not (noted or blank or pressed and self.guess.buttons):
            self.staying = False
            return False
        self.staying = True
        self.world.assumed.add("A-24")  # the panel's loader is listening too
        self._later(0, lambda: self.wheel.panel.reset("loader", 1 << 28 | 1 << 26))
        self.next = dict.fromkeys(SLOTS, 0)
        self._later(APPEARS, self._appear)
        if noted and not self.guess.keeps_note:
            self._forget(lambda: None)
        return True

    def _appear(self) -> None:
        self.visible = True

    def _later(self, delay: int, action: Callable[[], None]) -> None:
        """Unless the chip loses power or restarts first."""
        epoch = self.chip.epoch
        self.world.after(delay, lambda: action() if self.chip.epoch == epoch else None)

    def _forget(self, then: Callable[[], None]) -> None:
        """Clear the note. Flash can only do that by erasing its page and writing the rest back."""
        chip = self.chip
        kept = bytes(1) + bytes(chip.flash[NOTE + 1:NOTE + NOTE_SIZE])
        time = ERASE + NOTE_SIZE // 2 * PROGRAM
        chip.busy_flash = (self.world.time + time, NOTE, PAGE)

        def done() -> None:
            chip.flash[NOTE:NOTE + PAGE] = kept.ljust(PAGE, b"\xff")
            then()
        self._later(time, done)

    # -- packets ----------------------------------------------------------------------------
    def offer(self, packet: bytes) -> bool:
        """The computer tries to hand over a packet. False: not now, try again."""
        if not self.visible or self.busy:
            return False
        packet = unfilled(packet)
        tag = packet[1] if len(packet) > 2 and packet[0] == 1 else None
        if packet == FINISH_PACKET:
            self.busy = True
            self._answer()
            self._forget(self._restart)
        elif len(packet) == 3 and tag is not None and tag - 1 in SLOTS:
            self._erase(tag - 1)
        elif len(packet) == 64 and tag in SLOTS and packet[2] == BLOCK_DATA:
            self._block(tag, packet)
        else:
            self.refused.append(packet[:3].hex())
            self._answer(REFUSED)
        return True

    def _answer(self, verdict: int = 0) -> None:
        if self.guess.replies:
            self.answers.append(answer(verdict))

    def _place(self, tag: int) -> tuple[Chip | None, bytearray, int]:
        """The chip, its memory, and where its program starts."""
        if tag in self.others:
            return None, self.others[tag], 0
        chip = self.chip if tag == MAIN else self.wheel.panel
        return chip, chip.flash, 0x10000

    def _erase(self, tag: int) -> None:
        if tag in self.others and not self.others[tag]:
            self.others[tag][:] = self.world.rng.randbytes(SLOTS[tag])  # the program we never read
        chip, flash, start = self._place(tag)
        self.busy, self.next[tag] = True, 0
        pages = iter(range(start, start + SLOTS[tag], PAGE))
        # the main chip answers 1.5 s into its erase, the others at once. What it does until then is unknown (EV-341)
        early = start if tag != MAIN else start + int(SLOTS[tag] * 0.43) // PAGE * PAGE

        def one(done: int | None = None) -> None:
            if done is not None:
                flash[done:done + PAGE] = b"\xff" * PAGE
            at = next(pages, None)
            if at is None:
                self.busy = False
                self._answer(ERASED)
                return
            if at == early:
                self._answer()
            if chip:
                chip.busy_flash = (self.world.time + ERASE, at, PAGE)
            self._later(ERASE, lambda: one(at))
        one()

    def _block(self, tag: int, packet: bytes) -> None:
        chip, flash, start = self._place(tag)
        number = int.from_bytes(packet[3:5], "little") if self.guess.by_number else self.next[tag]
        self.next[tag] = number + 1
        at, data = start + number * BLOCK_DATA, packet[5:5 + BLOCK_DATA]
        end = start + SLOTS[tag]
        if at >= end or len(flash) < end:
            self.refused.append(f"block {number} for {tag:#x}")
            return
        self.busy = True
        time = BLOCK_DATA // 2 * PROGRAM
        if chip:
            chip.busy_flash = (self.world.time + time, at, BLOCK_DATA)

        def done() -> None:
            for i in range(0, min(BLOCK_DATA, end - at), 2):
                if flash[at + i:at + i + 2] == b"\xff\xff":  # the chip refuses to write twice
                    flash[at + i:at + i + 2] = data[i:i + 2]
                elif flash[at + i:at + i + 2] != data[i:i + 2]:
                    self.world.misuse[f"chip {tag:#x}: written without erasing"] += 1
            self.busy = False
            self._answer()
        self._later(time, done)

    def _restart(self) -> None:
        self.chip.reset("software", 1 << 28 | 1 << 26)
        self.wheel.panel.reset("software", 1 << 28 | 1 << 26)

    def whole(self, tag: int) -> bool:
        """Does the motor chip or radio have a complete program?"""
        stored = bytes(self.others[tag])
        return not stored or any(stored == p.ljust(SLOTS[tag], b"\xff") for p in self.good[tag])


class Updater:
    """A computer that installs something the way the stock Tuner does."""

    def __init__(self, wheel: Wheel, packets: Iterable[bytes], *, lose: int | None = None,
                 wait_for_answers: bool = False, enter: bool = True):
        self.wheel, self.loader, self.packets = wheel, wheel.loader, list(packets)
        self.lose, self.wait = lose, wait_for_answers
        self.sent, self.result = 0, ""
        self.enter = enter
        self._drive(self._steps())

    def _drive(self, steps: Generator[int, None, None]) -> None:
        delay = next(steps, None)
        if delay is not None:
            self.wheel.world.after(delay, lambda: self._drive(steps))

    def _steps(self) -> Generator[int, None, None]:
        w, loader = self.wheel, self.loader
        if self.enter:
            w.computer.outgoing.append(ENTER_BOOT_PACKET)
        for _ in range(60_000):
            if loader.visible:
                break
            yield MS
        else:
            self.result = "the loader never appeared"
            return
        for number, packet in enumerate(self.packets):
            waited, answers = 0, len(loader.answers)
            while number != self.lose and not loader.offer(packet):
                yield MS
                waited += 1
                if not w.powered or w.main.state != "loader" or waited > 10_000:
                    self.result = f"the wheel went away at packet {number}"
                    return
            self.sent += 1
            yield 3500 * MS if len(packet) == 3 and packet != FINISH_PACKET else MS
            while self.wait and len(loader.answers) == answers:
                yield MS
                waited += 1
                if waited > 5000:
                    self.result = f"no answer to packet {number}"
                    return
        self.result = "finished"
