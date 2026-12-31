"""Offline model of the base-firmware update (EV-093, EV-148 to EV-152). No device transport.

The wire bytes are the stock Tuner's, re-read from its code and matched against the loader's
own tag list. They replace the ones modelled from EV-110:

- erase one chip: `01 <tag+1> 00`
- block: 64 bytes, `01 <tag> 38 <block number LE16> <56 data bytes>`, padded with 0xff
- finish and restart, once at the end: `01 83 00`

What the base loader does with them is partly inferred. Its command handler is in the
5.6 KB we don't have, so this model follows the complete loader found in the pedals image,
which knows the same tags: it writes blocks where their number says, checks nothing, and
starts any program whose first word isn't blank. Entering update mode also wipes the end
of the main program (EV-150), so the main chip has to be rewritten every time.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
import struct

BLOCK_DATA = 56
MIN_PACKAGE_LEN = 0x48000 + 1
SKIP_RANGE = (0x42000, 0x48000)
ENTER_BOOT_PACKET = bytes((0x67, 0x64))
FINISH_PACKET = bytes((1, 0x83, 0))

RADIO, MOTOR, PANEL, MAIN = 0xC0, 0xA0, 0xB0, 0x80
OUR_TAGS = (PANEL, MAIN)  # the only chips an OpenVelocity update may write
# Erased by the stock program when it enters update mode, as offsets in the main program.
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


def _packets(package: StockPackage, tags: Iterable[int]) -> Iterator[bytes]:
    for tag in tags:
        data = package.part(tag)
        yield boot_packet_erase(tag)
        for index in range(package.block_count(len(data))):
            yield boot_packet_block(tag, index, data[index * BLOCK_DATA:(index + 1) * BLOCK_DATA])
    yield boot_packet_finish()


def stock_plan(package: StockPackage) -> list[bytes]:
    """What the stock Tuner sends, including the motor controller. For the model only."""
    return list(_packets(package, TAGS))


def safe_plan(package: StockPackage, installed: StockPackage, tags: Iterable[int]) -> list[bytes]:
    """Packets for one of our updates: panel and main chip only, never the motor or radio."""
    tags = tuple(tags)
    if any(tag not in OUR_TAGS for tag in tags) or len(set(tags)) != len(tags):
        raise PackageError("only the panel and the main chip may be written, once each")
    if not tags or tags[-1] != MAIN:
        raise PackageError("the main chip must be rewritten, and last: entering update mode damages it")
    if package.variant != installed.variant:
        raise PackageError("package and wheel are different variants")
    for tag in TAGS:
        if tag not in tags and package.part(tag) != installed.part(tag):
            raise PackageError(f"package changes chip {tag:#x}, which this plan does not write")
    packets = list(_packets(package, tags))
    check_packets(packets)
    return packets


def check_packets(packets: Iterable[bytes]) -> None:
    """Last check before a transport: refuse anything but our two chips' packets."""
    allowed = {FINISH_PACKET, *(boot_packet_erase(tag) for tag in OUR_TAGS)}
    for packet in packets:
        block = (len(packet) == 64 and packet[0] == 1 and packet[1] in OUR_TAGS
                 and packet[2] == BLOCK_DATA)
        if not block and packet not in allowed:
            raise PackageError(f"refused packet {packet[:3].hex()}")


class BootDevice:
    """A virtual wheel base: four chips' flash and the loader's packet handling."""

    def __init__(self, installed: StockPackage):
        self.variant = installed.variant
        self.flash = {tag: bytearray(installed.part(tag)) for tag in TAGS}
        self.state = "normal"
        self.unlock_armed = False  # the running program's gate for 67 64 (EV-109)
        self.connected = True
        self.touched: set[int] = set()
        self.lost = 0

    def _require_io(self) -> None:
        if not self.connected:
            raise ConnectionError("virtual wheel disconnected")

    def power_cycle(self) -> None:
        """The loader stays put until an update finishes, as the pedals loader does."""
        self.connected = True

    def feed(self, raw: bytes) -> bytes | None:
        """Handle one packet. Returns the loader's reply, if it sends one."""
        self._require_io()
        if raw == ENTER_BOOT_PACKET:
            if self.state != "normal" or not self.unlock_armed:
                raise SimulationError("67 64 ignored: not running, or not armed (EV-109)")
            main = self.flash[MAIN]
            wiped = range(ENTRY_WIPE[0], min(ENTRY_WIPE[1], len(main)))
            main[wiped.start:wiped.stop] = b"\xff" * len(wiped)
            self.state = "boot"
            return None
        if self.state != "boot":
            raise SimulationError("not in update mode")
        if len(raw) < 3 or raw[0] != 1:
            raise SimulationError(f"unknown packet {raw[:3].hex()}")
        command = raw[1]
        if raw == FINISH_PACKET:
            blank = bytes(self.flash[MAIN][:4]) == b"\xff" * 4
            self.state = "boot" if blank else "normal"
            self.unlock_armed = False
        elif command - 1 in TAGS and len(raw) == 3:
            self.flash[command - 1][:] = b"\xff" * len(self.flash[command - 1])
            self.touched.add(command - 1)
        elif command in TAGS and len(raw) == 64 and raw[2] == BLOCK_DATA:
            start = struct.unpack_from("<H", raw, 3)[0] * BLOCK_DATA
            flash = self.flash[command]
            data = raw[5:5 + max(0, min(BLOCK_DATA, len(flash) - start))]
            if any(b != 0xFF for b in flash[start:start + len(data)]):
                raise SimulationError(f"chip {command:#x}: write to flash that is not erased")
            flash[start:start + len(data)] = data
            self.touched.add(command)
        else:
            raise SimulationError(f"unknown packet {raw[:3].hex()}")
        return bytes((1, command, 0))

    def runs(self, package: StockPackage) -> bool:
        """True if the wheel left update mode with exactly this package on every chip."""
        return self.state == "normal" and all(
            bytes(self.flash[tag]) == package.part(tag) for tag in TAGS)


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
                if wait_for_replies:
                    raise SimulationError(f"no reply to packet {number}; stopped before finishing")
                continue
            self.device.feed(packet)
            if number == disconnect_after:
                self.device.connected = False
                raise ConnectionError(f"simulated disconnect after packet {number}")
