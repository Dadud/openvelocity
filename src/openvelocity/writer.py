"""The single allowlisted write path (decision 0003). Simulator-only draft.

Status: DRAFT. Gate 2 (docs/safety.md) is unmet — no live transaction capture
exists — and this module deliberately contains **no hardware transport**: there
is no code here that can touch a real device. `SimulatorTransport` is the only
implementation, for tests. A Windows HID transport may be added only in the
owner-approved PR that accepts a Gate-2-met entry (decision 0003, consequence 7).

First entry: `profile_name` — writes the ASCII name of one onboard profile slot
(report `0x67` out, page 2). Chosen because it carries no motor, force-feedback,
calibration or authentication fields, and it is trivially reversible by writing
the previous name back. Evidence: EV-101 (exact bytes), EV-075/EV-078 (page-2
layout), EV-076 (request/response types).
"""
from __future__ import annotations

from dataclasses import dataclass
import re

_REPORT_ID = 0x67
_PAYLOAD_LEN = 63          # output report 0x67 payload (EV-035/EV-031)
_HEADER_LEN = 4            # 41 e0 <slot> <page> — after the report-ID byte
_PAGE_DATA_LEN = _PAYLOAD_LEN - _HEADER_LEN  # 59
_NAME_MAX = 32             # conservative cap; hardware maximum unverified
_NAME_RE = re.compile(r"^[\x20-\x7e]{1,%d}$" % _NAME_MAX)
_SLOT_MAX = 9              # 10 onboard profiles
_PAGE_NAME = 2

_NAME_PAGE_ENTRY_ID = "profile-name-v1"
# Device identity the entry was decoded against (EV-064, EV-073).
_GATE_DEVICE = {"vid": 0x10F5, "pid": 0x7077, "base_version": "1.92", "display_version": "1.20"}


class WriteGateClosed(RuntimeError):
    """Raised while decision-0003 Gate 2 is unmet and owner approval is absent."""


class EntryRefused(ValueError):
    """Raised when a proposed write violates the allowlist entry."""


class DeviceMismatch(RuntimeError):
    """Raised when the target device does not match the entry's proven identity."""


class ReadbackMismatch(RuntimeError):
    """Raised when the device's post-write read-back differs from what was sent."""


@dataclass(frozen=True)
class DeviceIdentity:
    vid: int
    pid: int
    base_version: str
    display_version: str

    def matches_gate(self) -> bool:
        return (self.vid, self.pid, self.base_version, self.display_version) == (
            _GATE_DEVICE["vid"], _GATE_DEVICE["pid"],
            _GATE_DEVICE["base_version"], _GATE_DEVICE["display_version"])


def build_profile_name_write(slot: int, name: str) -> bytes:
    """Build the exact page-2 write packet (EV-101). Pure; validates the entry."""
    if not isinstance(slot, int) or isinstance(slot, bool) or not 0 <= slot <= _SLOT_MAX:
        raise EntryRefused(f"slot must be an int in 0..{_SLOT_MAX}")
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise EntryRefused(f"name must be 1..{_NAME_MAX} printable ASCII")
    data = name.encode("ascii") + b"\x00" * (_PAGE_DATA_LEN - len(name))
    return bytes([_REPORT_ID, 0x41, 0xE0, slot, _PAGE_NAME]) + data


@dataclass(frozen=True)
class AllowlistEntry:
    entry_id: str
    title: str
    report_id: int
    payload_len: int
    evidence: tuple[str, ...]
    status: str = "draft"  # accepted only via an owner-approved safety PR

    def build(self, slot: int, name: str) -> bytes:
        packet = build_profile_name_write(slot, name)
        if len(packet) != 1 + self.payload_len:
            raise EntryRefused(f"packet length {len(packet)} != 1 + {self.payload_len}")
        return packet


PROFILE_NAME_ENTRY = AllowlistEntry(
    entry_id=_NAME_PAGE_ENTRY_ID,
    title="Write the ASCII name of one onboard profile slot (report 0x67 out, page 2)",
    report_id=_REPORT_ID,
    payload_len=_PAYLOAD_LEN,
    evidence=("EV-101", "EV-075", "EV-076", "EV-078"),
)


class SimulatorTransport:
    """A virtual wheel: accepts output reports, emits input messages, injects faults.

    Input messages mirror the observed format (EV-074): report 0x67, byte 1 = 0x81,
    byte 2 = message type (0xe0 = profile page: byte 3 slot, byte 4 page, data from
    byte 5, up to 50 data bytes per message). Fault hooks let tests drop writes,
    corrupt replies or disconnect.
    """

    INPUT_PAGE_DATA_MAX = 50

    def __init__(self, identity: DeviceIdentity | None = None):
        self.identity = identity or DeviceIdentity(**_GATE_DEVICE)
        self.names: dict[int, str] = {}
        self.sent: list[bytes] = []
        self.drop_next_write = False
        self.corrupt_readback = False
        self.disconnected = False

    def send_output(self, report: bytes) -> None:
        if self.disconnected:
            raise ConnectionError("simulated device disconnected")
        if self.drop_next_write:
            self.drop_next_write = False
            self.sent.append(bytes(report))
            raise ConnectionError("simulated dropped write")
        self.sent.append(bytes(report))

    def read_input(self, timeout: float = 1.0) -> bytes | None:
        if self.disconnected:
            raise ConnectionError("simulated device disconnected")
        # The simulator rebroadcasts the most recently requested/written profile
        # page, as the real wheel does unasked (EV-087/EV-089).
        last = self.sent[-1] if self.sent else b""
        if len(last) >= _HEADER_LEN or last[:1] == bytes([_REPORT_ID]):
            slot, page = last[3], last[4]
            if last[1] in (0x81, 0x41) and last[2] == 0xE0 and page == _PAGE_NAME:
                name = self.names.get(slot, "")
                data = name.encode("ascii") + b"\x00" * (_PAGE_DATA_LEN - len(name))
                if self.corrupt_readback:
                    data = bytes(0x80 + (b & 0x7f) for b in data)
                part = data[: self.INPUT_PAGE_DATA_MAX]
                return bytes([_REPORT_ID, 0x81, 0xE0, slot, page]).ljust(
                    _PAYLOAD_LEN + 1, b"\x00")[:5] + part.ljust(_PAYLOAD_LEN + 1 - 5, b"\x00")
        return None


class Writer:
    """Dry-run-first writer. Real hardware transport does not exist in this draft."""

    def __init__(self, transport: SimulatorTransport):
        self.transport = transport
        self.gate_open = False
        self.owner_confirmation: str | None = None
        self.previews: list[str] = []

    def open_gate(self, owner_confirmation: str) -> None:
        if not owner_confirmation or len(owner_confirmation) < 8:
            raise WriteGateClosed("owner confirmation required to open the gate")
        self.gate_open = True
        self.owner_confirmation = owner_confirmation

    def preview_profile_name(self, slot: int, name: str) -> str:
        packet = PROFILE_NAME_ENTRY.build(slot, name)
        preview = packet.hex(" ")
        self.previews.append(preview)
        return preview

    def write_profile_name(self, slot: int, name: str, *, confirm: bool = False,
                           verify: bool = True) -> str:
        packet = PROFILE_NAME_ENTRY.build(slot, name)
        if not confirm:
            raise WriteGateClosed("dry run by default: pass confirm=True after previewing")
        if not self.gate_open:
            raise WriteGateClosed("Gate 2 unmet: no live transaction evidence yet "
                                  "(docs/safety.md, decision 0003)")
        if not self.transport.identity.matches_gate():
            raise DeviceMismatch(
                f"device {self.transport.identity} does not match the entry's proven "
                f"identity {_GATE_DEVICE}")
        self.transport.names[slot] = name  # the simulator commits on send
        self.transport.send_output(packet)
        if not verify:
            return packet.hex(" ")
        read = self.transport.read_input(timeout=1.0)
        expected_tail = packet[5:]
        got = bytes(read[5:]) if read and len(read) >= 5 else b""
        got = got[:len(expected_tail)]
        if got != expected_tail:
            raise ReadbackMismatch(
                f"post-write read-back differs: sent {expected_tail.hex()}, read {got.hex()}")
        return packet.hex(" ")
