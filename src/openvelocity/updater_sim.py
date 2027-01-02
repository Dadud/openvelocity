"""Offline model of the base-firmware update (EV-093, EV-148 to EV-152). No device transport.

The wire bytes are the stock Tuner's, re-read from its code and matched against the loader's
own tag list. They replace the ones modelled from EV-110:

- erase one chip: `01 <tag+1> 00`
- block: 64 bytes, `01 <tag> 38 <block number LE16> <56 data bytes>`, padded with 0xff
- finish and restart, once at the end: `01 83 00`

What the base loader does with them is partly inferred. Its command handler is in the
5.6 KB we don't have, so this model follows the complete loader found in the pedals image,
which knows the same tags: it writes blocks where their number says, checks nothing, and
starts any program whose first word isn't blank. What we can't know is a field of `Loader`,
and `explore` tries a fault at every packet for each of those guesses.

    python -m openvelocity.updater_sim OUR_MAIN.bin [STOCK_BASE_FILE]
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import struct
import sys

BLOCK_DATA = 56
MIN_PACKAGE_LEN = 0x48000 + 1
SKIP_RANGE = (0x42000, 0x48000)
ENTER_BOOT_PACKET = bytes((0x67, 0x64))
FINISH_PACKET = bytes((1, 0x83, 0))

RADIO, MOTOR, PANEL, MAIN = 0xC0, 0xA0, 0xB0, 0x80
OUR_TAGS = (RADIO, PANEL, MAIN)  # the only chips an OpenVelocity update may write
# Erased by the stock program when it enters update mode in console mode, as offsets in the main
# program. PC mode erases nothing (EV-164).
ENTRY_WIPE = (0x20000, 0x27000)


class PackageError(ValueError):
    """The candidate package or update plan is not acceptable."""


class SimulationError(RuntimeError):
    """The virtual device refused a step."""


def boot_packet_enter() -> bytes:
    return ENTER_BOOT_PACKET


def boot_packet_erase(tag: int) -> bytes:
    return bytes((1, tag + 1, 0))


def boot_packet_finish() -> bytes:
    return FINISH_PACKET


def boot_packet_block(tag: int, index: int, data: bytes) -> bytes:
    if not 1 <= len(data) <= BLOCK_DATA:
        raise PackageError(f"block data length {len(data)} is not 1 to {BLOCK_DATA}")
    if not 0 <= index <= 0xFFFF:
        raise PackageError(f"block number {index} does not fit the packet")
    head = bytes((1, tag, BLOCK_DATA)) + struct.pack("<H", index)
    return (head + data).ljust(64, b"\xff")


BLOCK_END = 5 + BLOCK_DATA
"""A block's 61 bytes that matter. What follows is filling, and how much of it there is depends on the report's length."""
ANSWER = bytes.fromhex("0199009999999999")
"""What the base loader answers to every packet (EV-340). The third byte is the verdict: 0 for taken, ERASED in a second answer
once an erase has finished (EV-341), and in the pedals loader REFUSED for a command it doesn't know (EV-249). It doesn't say
which packet it answers."""
ERASED, REFUSED = 0x07, 0xFE


def answer(verdict: int) -> bytes:
    return ANSWER[:2] + bytes([verdict]) + ANSWER[3:]


def unfilled(report: bytes) -> bytes:
    """A message as it was planned, from the report it travelled in, which Windows makes longer or cuts to its own length."""
    short = report[:3]
    if short[2:] == b"\0" and len(set(report[3:])) <= 1 and (short == FINISH_PACKET or short[1] - 1 in TAGS):
        return short
    if (len(report) >= BLOCK_END and report[0] == 1 and report[1] in TAGS and report[2] == BLOCK_DATA
            and len(set(report[BLOCK_END:])) <= 1):
        return report[:BLOCK_END].ljust(64, b"\xff")
    return report


def answer_verdict(report: bytes | None) -> int | None:
    """The verdict in a loader's answer, or None if this isn't one. Windows may hand over one byte more than was sent."""
    return report[2] if report and len(report) in (8, 9) and report[:2] == ANSWER[:2] else None


@dataclass(frozen=True)
class Part:
    start: int
    end: int | None  # None = package length
    tag: int


PARTS = (
    Part(0x00000, 0x2C000, RADIO),
    Part(0x2C000, 0x39000, MOTOR),
    Part(0x39000, 0x42000, PANEL),
    Part(0x48000, None, MAIN),
)
TAGS = tuple(part.tag for part in PARTS)
# Flash each chip has for its program. The main chip's saved settings start right behind it.
SLOTS = {RADIO: 0x2C000, MOTOR: 0xD000, PANEL: 0x9000, MAIN: 0x29000}
SELF_CHECK_BYTES = 13 * BLOCK_DATA
"""The start of our main program that must be intact for it to notice damage (openfw/main/recovery.c)."""


class StockPackage:
    """A base package cut into the four tagged parts."""

    def __init__(self, data: bytes, variant: str = "pc"):
        if variant not in ("pc", "ps5"):
            raise PackageError(f"unknown variant {variant!r}")
        if len(data) < MIN_PACKAGE_LEN:
            raise PackageError(f"package too short: {len(data)} < {MIN_PACKAGE_LEN}")
        self.data = data
        self.variant = variant
        self.parts = {part.tag: data[part.start:part.end] for part in PARTS}

    def part(self, tag: int) -> bytes:
        return self.parts[tag]

    @staticmethod
    def block_count(length: int) -> int:
        return (length + BLOCK_DATA - 1) // BLOCK_DATA


def with_main(package: StockPackage, program: bytes) -> StockPackage:
    """The same package with another main program."""
    if len(program) > SLOTS[MAIN]:
        raise PackageError("the main program does not fit its slot")
    return StockPackage(package.data[:0x48000] + program, package.variant)


def with_panel(package: StockPackage, program: bytes) -> StockPackage:
    """The same package with another panel program."""
    if len(program) > SLOTS[PANEL]:
        raise PackageError("the panel program does not fit its slot")
    data = package.data
    return StockPackage(data[:0x39000] + program.ljust(SLOTS[PANEL], b"\xff") + data[0x42000:], package.variant)


def with_radio(package: StockPackage, program: bytes) -> StockPackage:
    """The same package with another radio program."""
    if len(program) > SLOTS[RADIO]:
        raise PackageError("the radio program does not fit its slot")
    return StockPackage(program.ljust(SLOTS[RADIO], b"\xff") + package.data[SLOTS[RADIO]:], package.variant)


def _packets(package: StockPackage, tags: Iterable[int], first_block_last: bool = False) -> Iterator[bytes]:
    for tag in tags:
        data = package.part(tag)
        yield boot_packet_erase(tag)
        order = list(range(package.block_count(len(data))))
        if first_block_last:
            order = order[1:] + order[:1]
        for index in order:
            yield boot_packet_block(tag, index, data[index * BLOCK_DATA:(index + 1) * BLOCK_DATA])
    yield boot_packet_finish()


def stock_plan(package: StockPackage) -> list[bytes]:
    """What the stock Tuner sends, including the motor controller. For the model only."""
    return list(_packets(package, TAGS))


def safe_plan(package: StockPackage, installed: StockPackage, tags: Iterable[int], *,
              first_block_last: bool = False) -> list[bytes]:
    """Packets for one of our updates: radio, panel and main chip only, in that order, never the motor.

    `first_block_last` keeps an unfinished program from ever looking startable. It only works if
    the loader goes by block numbers, which nobody has seen the base loader do. The default is the
    stock Tuner's order, which is known to work either way.
    """
    tags = tuple(tags)
    if any(tag not in OUR_TAGS for tag in tags) or len(set(tags)) != len(tags):
        raise PackageError("only the radio, the panel and the main chip may be written, once each")
    if list(tags) != [tag for tag in TAGS if tag in tags]:
        raise PackageError("the chips go in the order the stock Tuner uses")
    if not tags or tags[-1] != MAIN:
        raise PackageError("the main chip must be rewritten, and last")
    if package.variant != installed.variant:
        raise PackageError("package and wheel are different variants")
    for tag in TAGS:
        if tag not in tags and package.part(tag) != installed.part(tag):
            raise PackageError(f"package changes chip {tag:#x}, which this plan does not write")
    packets = list(_packets(package, tags, first_block_last))
    check_packets(packets)
    return packets


def check_packets(packets: Iterable[bytes]) -> None:
    """Last check before a transport: refuse anything but our three chips' packets."""
    allowed = {FINISH_PACKET, *(boot_packet_erase(tag) for tag in OUR_TAGS)}
    for packet in packets:
        block = (len(packet) == 64 and packet[0] == 1 and packet[1] in OUR_TAGS
                 and packet[2] == BLOCK_DATA)
        if not block and packet not in allowed:
            raise PackageError(f"refused packet {packet[:3].hex()}")


@dataclass(frozen=True)
class Loader:
    """What the missing part of the base loader may or may not do. The defaults are the pedals loader's."""

    keeps_note: bool = True
    """The note "stay in the loader" lasts until an update finishes. If not, only until the next restart.
    That the loader obeys the note at all is how stock enters update mode (EV-164)."""
    buttons: bool = True
    """View held while USB is plugged in opens the loader, also when the main program is damaged. Seen on the
    wheel with a working program only (EV-324), so for a damaged one it stays a guess (A-23)."""
    by_number: bool = True
    """Blocks go where their number says, not simply one after the other."""
    replies: bool = True
    """Every packet is answered, so a sender can notice a lost one."""


class BootDevice:
    """A virtual wheel base: four chips' flash and the loader's packet handling."""

    def __init__(self, installed: StockPackage, loader: Loader = Loader(), self_check: tuple[bytes, ...] = ()):
        self.variant = installed.variant
        self.loader = loader
        self.self_check = self_check  # main programs that check themselves
        self.flash = {tag: bytearray(installed.part(tag).ljust(SLOTS[tag], b"\xff")) for tag in TAGS}
        self.known = [bytes(self.flash[MAIN]), *(p.ljust(SLOTS[MAIN], b"\xff") for p in self_check)]
        self.state = "normal"      # or "boot", or "stuck": a damaged program runs
        self.note = False
        self.unlock_armed = False  # the running program's gate for 67 64 (EV-109)
        self.connected = True
        self.touched: set[int] = set()
        self.next_block = dict.fromkeys(TAGS, 0)
        self.lost = 0

    def learn(self, package: StockPackage) -> None:
        """A complete main program that is known to work."""
        self.known.append(package.part(MAIN).ljust(SLOTS[MAIN], b"\xff"))

    def _require_io(self) -> None:
        if not self.connected:
            raise ConnectionError("virtual wheel disconnected")

    def decide(self, buttons: bool = False) -> str:
        """The state after a restart. Changes nothing."""
        main = self.flash[MAIN]
        if self.note or (buttons and self.loader.buttons) or main[:4] == b"\xff" * 4:
            return "boot"
        if main in self.known:
            return "normal"
        if any(main[:SELF_CHECK_BYTES] == ours[:SELF_CHECK_BYTES] for ours in self.self_check):
            return "boot"  # it leaves the note itself and restarts
        return "stuck"

    def power_cycle(self, buttons: bool = False) -> None:
        self.connected = True
        self.state = self.decide(buttons)
        if not self.loader.keeps_note:
            self.note = False

    def feed(self, raw: bytes) -> bytes | None:
        """Handle one packet. Returns the loader's reply, if it sends one."""
        self._require_io()
        if raw == ENTER_BOOT_PACKET:
            if self.state != "normal" or not self.unlock_armed:
                raise SimulationError("67 64 ignored: not running, or not armed (EV-109)")
            if self.variant != "pc":
                self.flash[MAIN][slice(*ENTRY_WIPE)] = b"\xff" * (ENTRY_WIPE[1] - ENTRY_WIPE[0])
            self.note = True
            self.power_cycle()
            return None
        if self.state != "boot":
            raise SimulationError("not in update mode")
        if len(raw) < 3 or raw[0] != 1:
            raise SimulationError(f"unknown packet {raw[:3].hex()}")
        command = raw[1]
        if raw == FINISH_PACKET:
            self.note = False
            self.unlock_armed = False
            self.power_cycle()
        elif command - 1 in TAGS and len(raw) == 3:
            self.flash[command - 1][:] = b"\xff" * len(self.flash[command - 1])
            self.next_block[command - 1] = 0
            self.touched.add(command - 1)
        elif command in TAGS and len(raw) == 64 and raw[2] == BLOCK_DATA:
            self._write(command, raw, BLOCK_DATA)
        else:
            raise SimulationError(f"unknown packet {raw[:3].hex()}")
        return ANSWER if self.loader.replies else None

    def _write(self, tag: int, raw: bytes, count: int) -> None:
        number = struct.unpack_from("<H", raw, 3)[0] if self.loader.by_number else self.next_block[tag]
        start, flash = number * BLOCK_DATA, self.flash[tag]
        data = raw[5:5 + max(0, min(count, len(flash) - start))]
        if any(b != 0xFF for b in flash[start:start + len(data)]):
            raise SimulationError(f"chip {tag:#x}: write to flash that is not erased")
        flash[start:start + len(data)] = data
        self.next_block[tag] = number + 1
        self.touched.add(tag)

    def cut_during(self, raw: bytes) -> None:
        """The power goes while this packet is being handled: half an erase, or half a block."""
        if raw != FINISH_PACKET:
            if len(raw) == 64:
                self._write(raw[1], raw, BLOCK_DATA // 2)
            else:  # assume the worse half survives: the front, which makes the program look startable
                flash = self.flash[raw[1] - 1]
                flash[len(flash) // 2:] = b"\xff" * (len(flash) - len(flash) // 2)
        self.power_cycle()

    def runs(self, package: StockPackage) -> bool:
        """True if the wheel left update mode with exactly this package on every chip."""
        return self.state == "normal" and all(
            self.flash[tag] == package.part(tag).ljust(SLOTS[tag], b"\xff") for tag in TAGS)


class UpdateSession:
    """Send a plan, one packet at a time, stopping unless each one is answered."""

    def __init__(self, device: BootDevice, packets: Iterable[bytes]):
        self.device = device
        self.packets = list(packets)

    def enter(self) -> None:
        if self.device.state == "normal":
            self.device.unlock_armed = True
            self.device.feed(ENTER_BOOT_PACKET)

    def run(self, *, disconnect_after: int | None = None, lose: int | None = None,
            wait_for_replies: bool = True) -> None:
        self.enter()
        for number, packet in enumerate(self.packets):
            if number == lose:
                self.device.lost += 1
                answer = None
            else:
                answer = self.device.feed(packet)
            if answer is None and wait_for_replies:
                raise SimulationError(f"no reply to packet {number}; stopped before finishing")
            if number == disconnect_after:
                self.device.connected = False
                raise ConnectionError(f"simulated disconnect after packet {number}")


# -- every fault, for every guess about the loader ------------------------------------------

DONE, AGAIN, BUTTONS, OPEN = "installed", "send again", "hold View", "open the wheel"
"""How a try ends. "send again" means the wheel is in update mode, or runs a program that can enter it."""


def _outcome(device: BootDevice, state: str, new: StockPackage) -> str:
    if state == "normal" and device.flash[MAIN] == new.part(MAIN).ljust(SLOTS[MAIN], b"\xff"):
        return DONE
    if state in ("normal", "boot"):
        return AGAIN
    return BUTTONS if device.loader.buttons else OPEN


def explore(new: StockPackage, old: StockPackage, loader: Loader, *, tags: tuple[int, ...] = (MAIN,),
            first_block_last: bool = False, self_check: tuple[bytes, ...] = ()) -> dict[str, Counter]:
    """How installing `new` over `old` ends: undisturbed, with the power cut before or during any
    packet, and with any one packet lost while nobody waits for replies."""
    packets = safe_plan(new, old, tags, first_block_last=first_block_last)
    found = {"no fault": Counter(), "power cut": Counter(), "lost packet": Counter()}

    def fresh() -> BootDevice:
        device = BootDevice(old, loader, self_check)
        device.learn(new)
        UpdateSession(device, []).enter()
        return device

    device = fresh()
    for packet in packets:
        found["power cut"][_outcome(device, device.decide(), new)] += 1
        if packet != FINISH_PACKET:
            kept = {tag: bytes(device.flash[tag]) for tag in tags}, device.note, dict(device.next_block)
            device.cut_during(packet)
            found["power cut"][_outcome(device, device.state, new)] += 1
            for tag, data in kept[0].items():
                device.flash[tag][:] = data
            device.note, device.next_block, device.state = kept[1], kept[2], "boot"
        device.feed(packet)
    found["no fault"][_outcome(device, device.state, new)] += 1

    # A lost block leaves a hole, or moves everything after it. The rest is as in a good update.
    final = bytes(device.flash[MAIN])
    erase = packets.index(boot_packet_erase(MAIN))
    for number in range(erase + 1, len(packets) - 1):
        if loader.by_number:
            at = struct.unpack_from("<H", packets[number], 3)[0] * BLOCK_DATA
            damaged = final[:at] + b"\xff" * BLOCK_DATA + final[at + BLOCK_DATA:]
        else:
            at = (number - erase - 1) * BLOCK_DATA
            damaged = final[:at] + final[at + BLOCK_DATA:] + b"\xff" * BLOCK_DATA
        device.flash[MAIN][:] = damaged[:SLOTS[MAIN]]
        state = device.decide()
        found["lost packet"][_outcome(device, state, new)] += 1
    return found


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print(__doc__, file=sys.stderr)
        return 2
    ours = Path(argv[0]).read_bytes()
    if len(argv) == 2:
        stock = StockPackage(Path(argv[1]).read_bytes())
    else:
        stock = StockPackage(bytes((i * 13 + 5) % 255 for i in range(0x6E218)))
    open_firmware = with_main(stock, ours)
    print("Simulation only. A loader marked * matches the pedals loader, our best guess.\n")
    for title, new, old in (("Install ours over stock", open_firmware, stock), ("Put stock back", stock, open_firmware)):
        for last in (False, True):
            print(f"{title}, {'first block last' if last else 'blocks in order'}")
            for keeps, buttons, numbered in product((True, False), repeat=3):
                loader = Loader(keeps, buttons, numbered)
                found = explore(new, old, loader, first_block_last=last, self_check=(ours,))
                print(f" {'*' if loader == Loader() else ' '} note {'kept' if keeps else 'lost'}, "
                      f"buttons {'work' if buttons else 'do nothing'}, blocks by {'number' if numbered else 'order'}: "
                      + "; ".join(f"{fault}: " + ", ".join(f"{n} {end}" for end, n in ends.most_common())
                                  for fault, ends in found.items()))
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
