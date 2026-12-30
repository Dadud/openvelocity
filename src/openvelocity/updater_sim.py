"""Offline simulator of the stock base-firmware update sequence (EV-093/EV-094).

Deterministic, stdlib-only, no real device transport. The virtual wheel models the
behaviour the static evidence supports: boot mode entered by host command, four
flashed parts addressed by tag, 56-byte numbered blocks, per-part erase and finish,
and the never-flashed range 0x42000–0x48000 (EV-097). Everything the evidence does
not pin down (erase/finish wire bytes, replies) is modelled symbolically and
documented as such.
"""
from __future__ import annotations

from dataclasses import dataclass, field

BLOCK_DATA = 56
MIN_PACKAGE_LEN = 0x48000 + 1
SKIP_RANGE = (0x42000, 0x48000)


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


class PackageError(ValueError):
    """The candidate package is not a strict stock PC/Xbox base package."""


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
    """The virtual wheel in boot mode (shows as PID 7078 on real hardware)."""

    def __init__(self, variant: str = "pc", base_version: str = "1.92"):
        self.variant = variant
        self.base_version = base_version
        self.state = "normal"  # normal → boot → complete, or error states
        self.flash: bytearray | None = None
        self.expected: bytes | None = None
        self.erased: set[int] = set()
        self.blocks: dict[int, dict[int, bytes]] = {}
        self.part_state: dict[int, str] = {}
        self.errors: list[str] = []
        self.disconnected = False
        self.event_log: list[str] = []

    def _log(self, event: str) -> None:
        self.event_log.append(event)

    def _require_io(self) -> None:
        if self.disconnected:
            raise ConnectionError("virtual wheel disconnected")

    def enter_boot_mode(self) -> None:
        self._require_io()
        if self.state != "normal":
            raise SimulationError(f"cannot enter boot mode from {self.state}")
        self.state = "boot"
        self._log("enter-boot")

    def connect(self) -> None:
        """Reconnect after a simulated disconnect; device state is retained."""
        self.disconnected = False

    def disconnect(self) -> None:
        self.disconnected = True

    def start_update(self, package: StockPackage) -> None:
        self._require_io()
        if self.state != "boot":
            raise SimulationError("wheel is not in boot mode")
        if package.variant != self.variant:
            self.errors.append("wrong-variant")
            self.state = "error-wrong-variant"
            raise SimulationError(f"incorrect variant {package.variant!r} for {self.variant!r} wheel")
        self.expected = package.data
        self.flash = bytearray(b"\xff") * len(package.data)
        self.blocks = {part.tag: {} for part in PARTS}
        self.part_state = {part.tag: "idle" for part in PARTS}
        self._log("update-armed")

    def erase(self, tag: int) -> None:
        self._require_io()
        self._in_update()
        if tag not in self.part_state:
            self.errors.append(f"unknown-tag-{tag:02x}")
            raise SimulationError(f"unknown tag {tag:#x}")
        self.erased.add(tag)
        self.blocks[tag] = {}
        self.part_state[tag] = "erased"
        self._log(f"erase-{tag:02x}")

    def write_block(self, tag: int, index: int, data: bytes) -> None:
        self._require_io()
        self._in_update()
        if tag not in self.part_state or tag not in self.erased:
            self.errors.append(f"write-before-erase-{tag:02x}")
            raise SimulationError(f"erase for tag {tag:#x} must come first")
        if not 1 <= len(data) <= BLOCK_DATA:
            # The stock app sends min(56, remaining); only the final block is short.
            self.errors.append(f"bad-block-length-{tag:02x}-{index}")
            raise SimulationError(f"block length {len(data)} out of range 1..{BLOCK_DATA}")
        self.blocks[tag][index] = bytes(data)
        self.part_state[tag] = "receiving"
        self._log(f"block-{tag:02x}-{index}")

    def finish_part(self, tag: int, package: StockPackage) -> None:
        self._require_io()
        self._in_update()
        expected = package.part(tag)
        count = StockPackage.block_count(len(expected))
        got = self.blocks.get(tag, {})
        missing = [i for i in range(count) if i not in got]
        if missing:
            self.errors.append(f"missing-block-{tag:02x}-{missing[0]}")
            self.state = f"error-missing-block-{tag:02x}"
            raise SimulationError(f"tag {tag:#x}: first missing block {missing[0]} of {count}")
        part = self.package_part(tag, package)
        start = self.part_start(tag, package)
        for i in range(count):
            chunk = got[i]
            want = expected[i * BLOCK_DATA:(i + 1) * BLOCK_DATA]
            if len(chunk) != BLOCK_DATA and i != count - 1:
                self.errors.append(f"short-block-{tag:02x}-{i}")
                self.state = f"error-short-block-{tag:02x}"
                raise SimulationError(f"tag {tag:#x}: block {i} short")
            if chunk != want:
                self.errors.append(f"verify-fail-{tag:02x}-{i}")
                self.state = f"error-verify-{tag:02x}"
                raise SimulationError(f"tag {tag:#x}: verification failed at block {i}")
            self.flash[start + i * BLOCK_DATA:start + (i + 1) * BLOCK_DATA] = chunk
        self.part_state[tag] = "complete"
        self._log(f"finish-{tag:02x}")

    def part_start(self, tag: int, package: StockPackage) -> int:
        for part in PARTS:
            if part.tag == tag:
                return part.start
        raise SimulationError(f"unknown tag {tag:#x}")

    def package_part(self, tag: int, package: StockPackage) -> bytes:
        return package.part(tag)

    def _in_update(self) -> None:
        if self.state == "error-missing-block" or self.state.startswith("error-"):
            raise SimulationError(f"device is in error state {self.state}")
        if self.state != "boot" or self.flash is None:
            raise SimulationError("update not armed")

    def is_complete(self) -> bool:
        return all(self.part_state.get(part.tag) == "complete" for part in PARTS)


class UpdateSession:
    """Drives a BootDevice through the stock sequence for one package. Deterministic."""

    def __init__(self, device: BootDevice, package: StockPackage):
        if device.variant != package.variant:
            raise SimulationError(
                f"incorrect variant {package.variant!r} for {device.variant!r} wheel")
        self.device = device
        self.package = package

    def arm(self) -> None:
        self.device.enter_boot_mode()
        self.device.start_update(self.package)

    def run_part(self, tag: int, *, corrupt_block: int | None = None,
                 stop_after_block: int | None = None,
                 disconnect_after_block: int | None = None) -> None:
        self.device.erase(tag)
        data = self.package.part(tag)
        count = StockPackage.block_count(len(data))
        for index in range(count):
            chunk = data[index * BLOCK_DATA:(index + 1) * BLOCK_DATA]
            if corrupt_block is not None and index == corrupt_block:
                chunk = bytes((chunk[0] ^ 0xFF,)) + chunk[1:]
            self.device.write_block(tag, index, chunk)
            if stop_after_block is not None and index == stop_after_block:
                return  # interrupted transfer: no finish, device stays in receiving
            if disconnect_after_block is not None and index == disconnect_after_block:
                self.device.disconnect()
                raise ConnectionError(f"simulated disconnect in tag {tag:#x} after block {index}")
        self.device.finish_part(tag, self.package)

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
