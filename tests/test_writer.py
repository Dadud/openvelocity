"""Tests for the allowlisted writer draft: construction, gates, simulator, faults."""
import pytest

from openvelocity.writer import (
    DeviceIdentity, DeviceMismatch, EntryRefused, PROFILE_NAME_ENTRY,
    ReadbackMismatch, SimulatorTransport, WriteGateClosed, Writer,
    build_profile_name_write,
)


def test_build_matches_the_decoded_command_bytes():
    packet = build_profile_name_write(2, "OV")
    assert packet[:5] == bytes.fromhex("6741e00202")
    assert packet[5:7] == b"OV"
    assert packet[7:] == bytes(57)
    assert len(packet) == 64


def test_entry_rejects_bad_slots_and_names():
    for slot, name in [(10, "x"), (-1, "x"), (True, "x"), (2, ""), (2, "nonsense é"),
                       (2, "a" * 33), ("2", "x"), (None, "x")]:
        with pytest.raises(EntryRefused):
            build_profile_name_write(slot, name)


def test_entry_build_checks_exact_length():
    with pytest.raises(EntryRefused):
        PROFILE_NAME_ENTRY.build(2, "a" * 60)


def test_dry_run_is_the_default_and_gate_stays_closed():
    t = SimulatorTransport()
    w = Writer(t)
    preview = w.preview_profile_name(2, "OV")
    assert preview.startswith("67 41 e0 02 02")
    assert t.sent == []  # preview never sends
    with pytest.raises(WriteGateClosed, match="dry run"):
        w.write_profile_name(2, "OV")
    with pytest.raises(WriteGateClosed, match="Gate 2"):
        w.write_profile_name(2, "OV", confirm=True)
    with pytest.raises(WriteGateClosed, match="owner confirmation"):
        w.open_gate("short")
    assert t.sent == []  # nothing reached the device


def test_simulator_round_trip_after_gate_and_confirmation():
    t = SimulatorTransport()
    w = Writer(t)
    w.open_gate("owner-2026-12-30")
    hexed = w.write_profile_name(2, "OV READY", confirm=True)
    assert hexed.startswith("67 41 e0 02 02")
    assert t.names[2] == "OV READY"


def test_device_gate_refuses_mismatched_identity():
    wrong = DeviceIdentity(vid=0x10F5, pid=0x7078, base_version="1.92", display_version="1.20")
    w = Writer(SimulatorTransport(wrong))
    w.open_gate("owner-2026-12-30")
    with pytest.raises(DeviceMismatch):
        w.write_profile_name(2, "OV", confirm=True)


def test_dropped_write_surfaces_as_connection_error():
    t = SimulatorTransport()
    w = Writer(t)
    w.open_gate("owner-2026-12-30")
    t.drop_next_write = True
    with pytest.raises(ConnectionError):
        w.write_profile_name(2, "OV", confirm=True)


def test_corrupted_readback_raises_mismatch():
    t = SimulatorTransport()
    w = Writer(t)
    w.open_gate("owner-2026-12-30")
    t.corrupt_readback = True
    with pytest.raises(ReadbackMismatch):
        w.write_profile_name(2, "OV", confirm=True)


def test_disconnected_simulator_refuses_sends():
    t = SimulatorTransport()
    w = Writer(t)
    w.open_gate("owner-2026-12-30")
    t.disconnected = True
    with pytest.raises(ConnectionError):
        w.write_profile_name(2, "OV", confirm=True)
