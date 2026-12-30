"""Offline simulator of the stock base-firmware update sequence (EV-093/EV-101/EV-109).

Deterministic, stdlib-only, no real device transport. The virtual wheel models the
behaviour the static evidence supports: boot mode entered by the `67 64` command
after the app-level unlock flag is armed (EV-109, FUN_080212b8), four flashed
parts addressed by tag, and the never-flashed range 0x42000-0x48000 (EV-097).

Wire packets are byte-exact per the Tuner's IL (EV-101, refined in EV-110):
erase/finish are raw 3-byte `01 <tag> 00` frames — byte-identical, told apart by
device state — and blocks are raw `01 <tag> 38 <offset LE16> <data>` frames with
offset = (56*index) mod 0x10000 (the Tuner casts the product to short). The
device tracks blocks with its own counter, so a skipped block surfaces as an
offset mismatch at the next packet.

What the evidence does not pin down (reply semantics, the exact bytes that arm
the device-side unlock flag) stays out of the model rather than guessed.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct

BLOCK_DATA = 56
MIN_PACKAGE_LEN = 0x48000 + 1
SKIP_RANGE = (0x42000, 0x48000)
ENTER_BOOT_PACKET = bytes((0x67, 0x64))


def boot_packet_enter() -> bytes:
    """SwitchBootMode wire bytes (Tuner 0x060009e2, EV-101)."""
    return ENTER_BOOT_PACKET


def boot_packet_erase(tag: int) -> bytes:
    """Erase packet: byte[3] {1, tag, 0} sent raw (Tuner WriteErase 0x060009e5)."""
    return bytes((1, tag, 0))


def boot_packet_finish(tag: int) -> bytes:
    """Finish packet: byte[3] {1, tag, 0} — identical to erase; the device
    tells them apart by its own state (Tuner WriteComplete 0x060009e7)."""
    return bytes((1, tag, 0))


def boot_packet_block(tag: int, index: int, data: bytes) -> bytes:
    """Block packet: {1, tag, 56, offset LE16, data} (Tuner WriteFirmware
    0x060009e6, offset = (56*index) & 0xFFFF)."""
    if len(data) > BLOCK_DATA:
        raise PackageError(f"block data {len(data)} > {BLOCK_DATA}")
    offset = (BLOCK_DATA * index) & 0xFFFF
    return bytes((1, tag, 0x38)) + struct.pack("<H", offset) + data


class PackageError(ValueError):
    """The candidate package is not a strict stock PC/Xbox base package."""


@dataclass(frozen=True)
class Part:
    start: int
    end: int | None  # None = package length
    tag: int


PARTS = (
    Part(0x00000, 0x2C000, 0xC0),
    Part(0x2C000, 0x39000, 0xA0),
    Part(0x39000, 0x42000, 0xB0),
    Part(0x48000, None, 0x80),
)


class StockPackage:
    """A validated stock base package cut into the four tagged parts."""

    def __init__(self, data: bytes, variant: str = "pc"):
        if variant not in ("pc", "ps5"):
            raise PackageError(f"unknown variant {variant!r}")
        if len(data) < MIN_PACKAGE_LEN:
            raise PackageError(f"package too short: {len(data)} < {MIN_PACKAGE_LEN}")
        self.data = data
        self.variant = variant
        parts = {}
        for part in PARTS:
            end = part.end if part.end is not None else len(data)
            if end <= part.start:
                raise PackageError(f"empty part for tag {part.tag:#x}")
            parts[part.tag] = data[part.start:end]
        self.parts = parts

    def part(self, tag: int) -> bytes:
        return self.parts[tag]

    @staticmethod
    def block_count(length: int) -> int:
        return (length + BLOCK_DATA - 1) // BLOCK_DATA


class SimulationError(RuntimeError):
    """The virtual device refused or failed a step, with its state."""


class BootDevice:
    """The virtual wheel: app states, boot-mode entry and the packet parser.

    Mirrors the on-chip flow (EV-109): the app arms an update (state 0x14 path),
    erases application pages and resets; after the reset the updater state
    machine waits for the raw boot-mode packets modelled here.
    """

    def __init__(self, variant: str = "pc", base_version: str = "1.92"):
        self.variant = variant
        self.base_version = base_version
        self.state = "normal"  # normal → boot → complete, or error states
        self.flash: bytearray | None = None
        self.erased: set[int] = set()
        self.blocks: dict[int, dict[int, bytes]] = {}
        self.expected_index: dict[int, int] = {}
        self.part_state: dict[int, str] = {}
        self.errors: list[str] = []
        self.disconnected = False
        self.unlock_armed = False  # the device-side gate for 67 64 (EV-109)
        self.event_log: list[str] = []

    # -- lifecycle ----------------------------------------------------------
    def arm_update(self, package: StockPackage) -> None:
        """The host-level 'IsUpdating' + state-0x14 path (FUN_080212b8)."""
        self._require_io()
        if self.state != "boot":
            raise SimulationError("wheel is not in boot mode")
        if package.variant != self.variant:
            self.errors.append("wrong-variant")
            self.state = "error-wrong-variant"
            raise SimulationError(
                f"incorrect variant {package.variant!r} for {self.variant!r} wheel")
        self.flash = bytearray(b"\xff") * len(package.data)
        self.blocks = {part.tag: {} for part in PARTS}
        self.expected_index = {part.tag: 0 for part in PARTS}
        self.part_state = {part.tag: "idle" for part in PARTS}
        self.event_log.append("update-armed")

    def enter_boot_mode(self) -> None:
        self._require_io()
        if self.state != "normal":
            raise SimulationError(f"cannot enter boot mode from {self.state}")
        if not self.unlock_armed:
            self.errors.append("boot-without-unlock")
            raise SimulationError("67 64 rejected: update not armed (EV-109 gate)")
        self.state = "boot"
        self.event_log.append("enter-boot")

    def arm_unlock(self) -> None:
        """Arm the device-side gate that lets 67 64 through (EV-109)."""
        self._require_io()
        self.unlock_armed = True

    def connect(self) -> None:
        self.disconnected = False

    def disconnect(self) -> None:
        self.disconnected = True

    def _require_io(self) -> None:
        if self.disconnected:
            raise ConnectionError("virtual wheel disconnected")

    # -- packet feed --------------------------------------------------------
    def feed(self, raw: bytes, package: StockPackage | None = None) -> None:
        """Parse one raw wire packet. Raises SimulationError on violations."""
        self._require_io()
        if raw == ENTER_BOOT_PACKET:
            self.enter_boot_mode()
            return
        if not raw or raw[0] != 1:
            self.errors.append("unknown-packet")
            raise SimulationError(f"unknown boot packet {raw[:2].hex()}")
        tag = raw[1]
        if len(raw) == 3:
            got = self.blocks.get(tag, {})
            complete = (
                package is not None
                and self.part_state.get(tag) == "receiving"
                and len(got) == StockPackage.block_count(len(package.part(tag)))
            )
            if complete:
                self._finish(tag, package)
            else:
                # (Re)erase: also the resume path — a close packet over a partial
                # block set discards the partials. Model decision: the real
                # device's exact partial-close behaviour is static-uncertain.
                self._erase(tag)
            return
        if raw[2] != 0x38:
            self.errors.append(f"bad-block-header-{tag:02x}")
            raise SimulationError(f"block header {raw[2]:#x} != 0x38")
        if tag not in self.erased:
            self.errors.append(f"write-before-erase-{tag:02x}")
            raise SimulationError(f"erase for tag {tag:#x} must come first")
        data = raw[5:]
        if not 1 <= len(data) <= BLOCK_DATA:
            self.errors.append(f"bad-block-length-{tag:02x}")
            raise SimulationError(f"block data length {len(data)} out of range 1..{BLOCK_DATA}")
        expected = self.expected_index.get(tag, 0)
        want_offset = (BLOCK_DATA * expected) & 0xFFFF
        got_offset = struct.unpack_from("<H", raw, 3)[0]
        if got_offset != want_offset:
            self.errors.append(f"missing-block-{tag:02x}-{expected}")
            self.state = f"error-missing-block-{tag:02x}"
            raise SimulationError(
                f"tag {tag:#x}: expected block {expected} (offset {want_offset:#06x}), "
                f"got offset {got_offset:#06x}")
        self.blocks[tag][expected] = data
        self.expected_index[tag] = expected + 1
        self.part_state[tag] = "receiving"
        self.event_log.append(f"block-{tag:02x}-{expected}")

    # -- internals ----------------------------------------------------------
    def _erase(self, tag: int) -> None:
        self._in_update()
        if tag not in self.part_state:
            self.errors.append(f"unknown-tag-{tag:02x}")
            raise SimulationError(f"unknown tag {tag:#x}")
        self.erased.add(tag)
        self.blocks[tag] = {}
        self.expected_index[tag] = 0
        self.part_state[tag] = "erased"
        self.event_log.append(f"erase-{tag:02x}")

    def _finish(self, tag: int, package: StockPackage) -> None:
        expected = package.part(tag)
        count = StockPackage.block_count(len(expected))
        got = self.blocks.get(tag, {})
        for i in range(count):
            chunk = got.get(i)
            want = expected[i * BLOCK_DATA:(i + 1) * BLOCK_DATA]
            if chunk is None:
                self.errors.append(f"missing-block-{tag:02x}-{i}")
                self.state = f"error-missing-block-{tag:02x}"
                raise SimulationError(f"tag {tag:#x}: missing block {i} of {count}")
            if chunk != want:
                self.errors.append(f"verify-fail-{tag:02x}-{i}")
                self.state = f"error-verify-{tag:02x}"
                raise SimulationError(
                    f"tag {tag:#x}: verification failed at block {i}")
            start = self._part_start(tag)
            self.flash[start + i * BLOCK_DATA:start + (i + 1) * BLOCK_DATA] = chunk
        self.part_state[tag] = "complete"
        self.event_log.append(f"finish-{tag:02x}")

    def _part_start(self, tag: int) -> int:
        for part in PARTS:
            if part.tag == tag:
                return part.start
        raise SimulationError(f"unknown tag {tag:#x}")

    def _in_update(self) -> None:
        if self.state.startswith("error-"):
            raise SimulationError(f"device is in error state {self.state}")
        if self.state != "boot" or self.flash is None:
            raise SimulationError("update not armed")

    def is_complete(self) -> bool:
        return all(self.part_state.get(part.tag) == "complete" for part in PARTS)


class UpdateSession:
    """Drives a BootDevice with real wire packets for one package. Deterministic."""

    def __init__(self, device: BootDevice, package: StockPackage):
        if device.variant != package.variant:
            raise SimulationError(
                f"incorrect variant {package.variant!r} for {device.variant!r} wheel")
        self.device = device
        self.package = package

    def arm(self) -> None:
        self.device.arm_unlock()
        self.device.feed(boot_packet_enter())
        self.device.arm_update(self.package)

    def run_part(self, tag: int, *, corrupt_block: int | None = None,
                 stop_after_block: int | None = None,
                 disconnect_after_block: int | None = None) -> None:
        pkg = self.package
        self.device.feed(boot_packet_erase(tag), pkg)
        data = pkg.part(tag)
        count = StockPackage.block_count(len(data))
        for index in range(count):
            chunk = data[index * BLOCK_DATA:(index + 1) * BLOCK_DATA]
            if corrupt_block is not None and index == corrupt_block:
                chunk = bytes((chunk[0] ^ 0xFF,)) + chunk[1:]
            self.device.feed(boot_packet_block(tag, index, chunk), pkg)
            if stop_after_block is not None and index == stop_after_block:
                return  # interrupted transfer: no finish, device stays receiving
            if disconnect_after_block is not None and index == disconnect_after_block:
                self.device.disconnect()
                raise ConnectionError(
                    f"simulated disconnect in tag {tag:#x} after block {index}")
        self.device.feed(boot_packet_finish(tag), pkg)

    def run(self, *, corrupt: tuple[int, int] | None = None,
            interrupt: tuple[int, int] | None = None,
            disconnect_at: tuple[int, int] | None = None) -> None:
        """Run all four parts. Fault arguments are (tag, block index)."""
        self.arm()
        for part in PARTS:
            kwargs = {}
            if corrupt and corrupt[0] == part.tag:
                kwargs["corrupt_block"] = corrupt[1]
            if interrupt and interrupt[0] == part.tag:
                kwargs["stop_after_block"] = interrupt[1]
            if disconnect_at and disconnect_at[0] == part.tag:
                kwargs["disconnect_after_block"] = disconnect_at[1]
            self.run_part(part.tag, **kwargs)
