"""Write our own look into the wheel's screen. This file opens no device. The one way to a real screen is `ScreenLink`, in the
file that also holds the chip installer's connection.

The screen is a module with its own memory, so its pictures and pages can't come with the main program. They are sent as the stock
Tuner sends its own four screen files (EV-356): in blocks of 32 KB, each in pieces of 56 bytes, then one message that
says which block that was, then a question. While the screen is busy or silent, both go again (EV-396). Stock's main program passes all of it on.
Ours doesn't, so the screen is written while the wheel still runs stock.

Two steps, with a look at the screen in between:

1. Our pictures go into slots no stock page uses. Nothing on the screen may change. If something does, the module has less memory
   than we think, and the pictures landed on stock's: stop, and let the Tuner's "Part Two" put them back.
2. Then the page file, which makes the pictures show.

The owner accepted this on 2027-01-02 (docs/decisions/0013-screen-write.md). Each step still needs their own press in the app.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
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
APPROVED = {   # SHA-256. Both are our work; the pages are ours put into the owner's 14ShowFile.bin. No other bytes may go to a real screen
    "pictures": "b807479c582001fa3962faa336f147fa2fa391c9d08e473828b38ad4739fa357",
    "pages": "77399826ec947a6cfee470ed5b5afccb892a25b47b03eeac66a8ea31eae07d8c",
}
BACK = "If the screen stays dark or shows nonsense, put its files back with the Tuner's Part Two."


class ScreenError(RuntimeError):
    """Nothing more was sent. The message says what to do and is safe to show."""


class Link(Protocol):
    simulated: bool

    def arm(self, step: "Step", spare: int) -> None:
        """The writer names what it is going to send. A real link takes only the approved files."""
        ...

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

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(b"".join(self.blocks)).hexdigest()


class Gate:
    """Lets through this step's blocks, in order and whole, and nothing else. A block may come again until the next one is written.
    `spare` is a block behind our pictures that nothing uses. What an earlier run left in stock's buffer goes there."""

    def __init__(self, step: Step, spare: int):
        last = step.first + len(step.blocks)
        slots = {n * BLOCK // SLOT for n in (spare, *range(step.first, last))}
        if not step.blocks or slots - {PAGES, *range(PICTURES, PICTURES_END)} or step.first <= spare < last:
            raise ScreenError("This plan goes to a place that isn't ours. Nothing was sent.")
        self.step, self.spare = step, keep(spare)
        self.plan, self.next = range(len(step.blocks) * len(pieces(bytes(BLOCK))) + 1), 0   # for the progress bar
        self.done, self.closed = 0, False
        self.part: list[bytes] = []       # the pieces since the last block was written
        self.wanted: list[list[bytes]] = []

    def check(self, packet: bytes) -> None:
        if self.closed or not self._planned(packet):
            self.closed = True
            raise ScreenError("Stopped before sending a message that isn't in the plan.")

    def _planned(self, packet: bytes) -> bool:
        if len(packet) != LENGTH:
            return False
        message = packet[:2 + packet[1]]
        if message.ljust(LENGTH, b"\0") != packet:
            return False
        if message == ASK:
            return not self.part
        if message == self.spare:
            return not self.part and not self.done
        if message == RESTART:
            self.closed = True
            return not self.part and self.done == len(self.step.blocks)
        if message[6:8] == WRITER.to_bytes(2, "big"):
            return self._block_ends(message)
        if not self.part:      # the block that was just written, or the next
            self.wanted = [pieces(b) for b in self.step.blocks[max(0, self.done - 1):self.done + 1]]
        at = len(self.part)
        self.wanted = [w for w in self.wanted if w[at:at + 1] == [message]]
        self.part.append(message)
        self.next = min(len(self.plan) - 1, self.done * len(pieces(bytes(BLOCK))) + at)
        return bool(self.wanted)

    def _block_ends(self, message: bytes) -> bool:
        first, whole = self.step.first, self.part
        if not whole:          # the same once more
            return bool(self.done) and message == keep(first + self.done - 1)
        for n in (self.done, self.done - 1):
            if 0 <= n < len(self.step.blocks) and message == keep(first + n) and whole == pieces(self.step.blocks[n]):
                self.done, self.part = max(self.done, n + 1), []
                return True
        return False


def plan(pictures: bytes, pages: bytes) -> tuple[Step, Step]:
    """Both steps, if the files are what they should be and go nowhere but our own slots and the page file's."""
    entries = dgus_icl.catalog(pictures)["entries"]
    if not entries or len(pictures) > (PICTURES_END - PICTURES) * SLOT - BLOCK:   # one block stays spare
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
        if not link.simulated and {s.name: s.fingerprint for s in steps} != APPROVED:
            raise ScreenError("These aren't the screen files this program was made for. Nothing was sent.")
        self.link, self.steps, self.say = link, steps, say
        self.spare = steps[0].first + len(steps[0].blocks)

    def write(self, number: int) -> None:
        """Step 0 or 1, from its beginning. Doing one again does no harm."""
        step = self.steps[number]
        if not self.link.stock_runs():
            raise ScreenError("The wheel has to run stock for this: only stock passes the screen's files on. Nothing was sent.")
        try:
            self.link.arm(step, self.spare)
            self.say(f"Writing the {step.name}: {len(step.blocks)} blocks. Leave the wheel on.")
            # An earlier run may have left something in stock's buffer. It would shift all that follows, so empty it first.
            if not self._kept(self.spare):
                raise ScreenError("The screen doesn't answer. Nothing of ours was sent.")
            for i, block in enumerate(step.blocks):
                self._block(step.first + i, block)
            self.link.send(RESTART.ljust(LENGTH, b"\0"))
            if not self.link.back():
                raise ScreenError(f"The {step.name} are written, but the wheel hasn't come back. Hold its power button for a second. " + BACK)
        except ConnectionError as exc:
            raise ScreenError("The wheel went away while its screen was written. Switch it on with stock and run this step again. " + BACK) from exc
        self.say(f"Done: the {step.name} are written, and the wheel is back.")

    def _block(self, number: int, block: bytes) -> None:
        for attempt in range(TRIES):
            if attempt:
                self.say("The screen didn't answer. Sending this block again.")
                # stock keeps what was left over and would put it in front of the next block, so empty that first
                self._kept(number)
            for piece in pieces(block):
                self._send(piece)
            if self._kept(number):
                return
        raise ScreenError("The screen doesn't answer. " + BACK)

    def _send(self, packet: bytes) -> None:
        self.link.send(packet.ljust(LENGTH, b"\0"))

    def _kept(self, number: int) -> bool:
        """Have the screen write what its buffer holds, until it says it did. As the Tuner does it on the real wheel (EV-396): the write
        message, 100 ms, a question; if the screen is busy or silent, half a second, and the write message again."""
        for _ in range(ASKS):
            self._send(keep(number))
            self._quiet(0.1)             # an answer to an earlier question must not count for this block
            self._send(ASK)
            while (answer := self.link.answer(0.5)) is not None:
                if (said := done(answer)) is not None:
                    if said:
                        return True
                    self._quiet(0.5)
                    break
        return False

    def _quiet(self, seconds: float) -> None:
        for _ in range(ASKS):
            if self.link.answer(seconds) is None:
                return
