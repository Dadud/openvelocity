"""Write our own look into the wheel's screen. This file reaches a simulated screen only.

The screen is a module with its own memory, so its pictures and pages can't come with the main program. They are sent as the stock
Tuner sends its own four screen files (EV-356): in blocks of 32 KB, each in pieces of 56 bytes, then one message that
says which block that was, then a question until the screen answers. Stock's main program passes all of it on.
Ours doesn't, so the screen is written while the wheel still runs stock.

Two steps, with a look at the screen in between:

1. Our pictures go into slots no stock page uses. Nothing on the screen may change. If something does, the module has less memory
   than we think, and the pictures landed on stock's: stop, and let the Tuner's "Part Two" put them back.
2. Then the page file, which makes the pictures show.

There is no connection to a real wheel. That needs decision 0013 accepted first (docs/decisions/0013-screen-write.md).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from . import dgus_catalog, dgus_icl

REPORT = 0x24
LENGTH = 64
BLOCK, PIECE, SLOT = 32 * 1024, 56, 256 * 1024
BUFFER = 0x8000            # where the screen keeps a block before it is written
WRITER = 0x00AA            # the variable that writes it
PAGES, PICTURES, PICTURES_END = 14, 48, 64
RESTART = bytes([REPORT, 10]) + bytes.fromhex("5aa5078200 0455aa5aa5")
TRIES = 3
ASKS = 20


class ScreenError(RuntimeError):
    """Nothing more was sent. The message says what to do and is safe to show."""


class Link(Protocol):
    simulated: bool

    def stock_runs(self) -> bool:
        """Only stock's main program passes these messages on."""
        ...

    def send(self, packet: bytes) -> None:
        """Raises ConnectionError when the wheel is gone."""
        ...

    def answer(self, seconds: float) -> bytes | None:
        """The next message of report 0x24, or None if none came in time."""
        ...

    def back(self) -> bool:
        """After a restart: wait until the wheel has gone and come back."""
        ...


def _message(frame: bytes) -> bytes:
    return bytes([REPORT, len(frame)]) + frame


def pieces(block: bytes) -> list[bytes]:
    """One block on its way into the screen's buffer. Addresses count words, so each piece has an even length."""
    if not 0 < len(block) <= BLOCK or len(block) % 2:
        raise ValueError("a block holds up to 32 KB, and an even number of bytes")
    found = []
    for at in range(0, len(block), PIECE):
        data = block[at:at + PIECE]
        found.append(_message(b"\x5a\xa5" + bytes([len(data) + 3, 0x82]) + (BUFFER + at // 2).to_bytes(2, "big") + data))
    return found


def keep(number: int) -> bytes:
    """What the buffer holds goes into this block of the screen's memory."""
    if not 0 <= number < 0x200:
        raise ValueError("the screen has no such block")
    return _message(bytes.fromhex("5aa50f8200aa5a02") + number.to_bytes(2, "big") + bytes.fromhex("80000022") + bytes(4))


ASK = _message(bytes.fromhex("5aa5048300aa01"))


def done(answer: bytes | None) -> bool | None:
    """Whether the screen has written its block. None if this isn't the answer to ASK."""
    if answer is None or len(answer) < 11 or answer[:1] != bytes([REPORT]) or answer[2:9] != bytes.fromhex("5aa5068300aa01"):
        return None
    return answer[9] == 0


@dataclass(frozen=True)
class Step:
    name: str
    first: int                 # block number
    blocks: tuple[bytes, ...]

    @staticmethod
    def of(name: str, slot: int, data: bytes) -> "Step":
        data += b"\xff" * (len(data) % 2)
        return Step(name, slot * (SLOT // BLOCK), tuple(data[i:i + BLOCK] for i in range(0, len(data), BLOCK)))


def plan(pictures: bytes, pages: bytes) -> tuple[Step, Step]:
    """Both steps, if the files are what they should be and go nowhere but our own slots and the page file's."""
    entries = dgus_icl.catalog(pictures)["entries"]
    if not entries or len(pictures) > (PICTURES_END - PICTURES) * SLOT:
        raise ScreenError("The picture file is empty or too large for its place.")
    if len(pages) > SLOT:
        raise ScreenError("The page file is too large for its place.")
    there = {e["id"] for e in entries}
    for page in dgus_catalog.parse_show(pages, include_details=True)["pages"]:
        for c in page["controls"]:
            d = c.get("details") or {}
            if d.get("icon_library") == PICTURES and c["type"] == 0:
                low, high = d["icon_bounds"]
                if not set(range(low, high + 1)) <= there:
                    raise ScreenError("The page file asks for pictures that aren't there. The two files don't belong together.")
    return Step.of("pictures", PICTURES, pictures), Step.of("pages", PAGES, pages)


class Writer:
    """Each step ends with the message that restarts the screen. In simulation stock's own program then restarts the whole wheel
    a third of a second later (EV-356), so the next step has to wait for it."""

    def __init__(self, link: Link, steps: tuple[Step, Step], say: Callable[[str], None] = lambda text: None):
        if not link.simulated:
            raise ScreenError("No real screen may be written yet (decision 0013).")
        self.link, self.steps, self.say = link, steps, say

    def write(self, number: int) -> None:
        """Step 0 or 1, from its beginning. Doing one again does no harm."""
        step = self.steps[number]
        if not self.link.stock_runs():
            raise ScreenError("The wheel has to run stock for this: only stock passes the screen's files on. Nothing was sent.")
        self.say(f"Writing the {step.name}: {len(step.blocks)} blocks. Leave the wheel on.")
        try:
            # An earlier run may have left something in stock's buffer. It would shift all that follows, so empty it first.
            self._send(keep(step.first))
            if not self._settled():
                raise ScreenError("The screen doesn't answer. Nothing of ours was sent.")
            for i, block in enumerate(step.blocks):
                self._block(step.first + i, block)
            self.link.send(RESTART.ljust(LENGTH, b"\0"))
            if not self.link.back():
                raise ScreenError(f"The {step.name} are written, but the wheel hasn't come back. Hold its power button for a second. "
                                  "If the screen stays dark or shows nonsense, put its files back with the Tuner's Part Two.")
        except ConnectionError as exc:
            raise ScreenError("The wheel went away while its screen was written. Switch it on with stock and run this step again. "
                              "If the screen stays dark or shows nonsense, put its files back with the Tuner's Part Two.") from exc
        self.say(f"Done: the {step.name} are written, and the wheel is back.")

    def _block(self, number: int, block: bytes) -> None:
        for attempt in range(TRIES):
            if attempt:
                self.say("The screen didn't answer. Sending this block again.")
                # stock keeps what was left over and would put it in front of the next block, so empty that first
                self._send(keep(number))
                self._settled()
            for piece in pieces(block):
                self._send(piece)
            self._send(keep(number))
            if self._settled():
                return
        raise ScreenError("The screen doesn't answer. If it stays dark or shows nonsense, put its files back with the Tuner's Part Two.")

    def _send(self, packet: bytes) -> None:
        self.link.send(packet.ljust(LENGTH, b"\0"))

    def _settled(self) -> bool:
        """Ask until the screen says it is done. The Tuner takes any answer for that; we look at what it says."""
        for _ in range(ASKS):
            self._send(ASK)
            while (answer := self.link.answer(0.5)) is not None:
                if (said := done(answer)) is not None:
                    if said:
                        return True
                    break
        return False
