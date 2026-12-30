"""Fault-matrix and byte-accuracy tests for the offline updater simulator."""
import struct

import pytest

from openvelocity.updater_sim import (
    BLOCK_DATA, BootDevice, MIN_PACKAGE_LEN, PackageError, SimulationError,
    StockPackage, UpdateSession, boot_packet_block, boot_packet_erase,
    boot_packet_enter, boot_packet_finish,
)


def make_package(size=0x6E218, variant="pc") -> StockPackage:
    """A deterministic fake package with the exact stock geometry."""
    body = bytes((i * 13 + 5) % 256 for i in range(size))
    return StockPackage(body, variant)


def test_wire_packets_match_the_tuner_il():
    assert boot_packet_enter() == bytes.fromhex("6764")
    assert boot_packet_erase(0xC0) == bytes.fromhex("01c000")
    assert boot_packet_finish(0x80) == bytes.fromhex("018000")
    data = bytes(range(56))
    packet = boot_packet_block(0x80, 2, data)
    assert packet == bytes.fromhex("018038") + struct.pack("<H", 112) + data
    # offset field wraps: part 1 has 3219 blocks, 56*1200 = 67200 > 0xFFFF
    wrapped = boot_packet_block(0xC0, 1200, data)
    assert struct.unpack_from("<H", wrapped, 3)[0] == (56 * 1200) & 0xFFFF == 0x680


def test_enter_boot_requires_the_unlock_gate():
    dev = BootDevice()
    with pytest.raises(SimulationError, match="not armed"):
        dev.feed(boot_packet_enter())
    dev.arm_unlock()
    dev.feed(boot_packet_enter())
    assert dev.state == "boot"


def test_happy_path_completes_and_flash_matches():
    pkg = make_package()
    dev = BootDevice()
    UpdateSession(dev, pkg).run()
    assert dev.is_complete()
    assert dev.state == "boot"
    assert bytes(dev.flash[:0x42000]) == pkg.data[:0x42000]
    assert bytes(dev.flash[0x48000:]) == pkg.data[0x48000:]


def test_skipped_range_is_never_flashed():
    pkg = make_package()
    dev = BootDevice()
    UpdateSession(dev, pkg).run()
    assert bytes(dev.flash[0x42000:0x48000]) == b"\xff" * 0x6000


def test_strict_validation_rejects_short_packages():
    with pytest.raises(PackageError):
        StockPackage(b"\x00" * (MIN_PACKAGE_LEN - 1))


def test_wrong_variant_is_refused():
    dev = BootDevice(variant="pc")
    with pytest.raises(SimulationError, match="incorrect variant"):
        UpdateSession(dev, StockPackage(make_package().data, variant="ps5"))
    assert dev.state == "normal"  # nothing was armed


def test_interrupted_transfer_stays_receiving_and_resumes():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    tag = 0xC0
    session.run_part(tag, stop_after_block=2)  # interrupted: no finish
    assert dev.part_state[tag] == "receiving"
    assert dev.state == "boot"
    session.run_part(tag)  # stock app re-sends the whole part on resume
    assert dev.part_state[tag] == "complete"


def test_missing_block_is_caught_by_the_offset_counter():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    dev.feed(boot_packet_erase(0xC0))
    for i in (0, 1, 2):
        chunk = pkg.part(0xC0)[i * BLOCK_DATA:(i + 1) * BLOCK_DATA]
        dev.feed(boot_packet_block(0xC0, i, chunk))
    with pytest.raises(SimulationError, match="expected block 3"):
        chunk = pkg.part(0xC0)[4 * BLOCK_DATA:5 * BLOCK_DATA]
        dev.feed(boot_packet_block(0xC0, 4, chunk))  # block 3 was dropped
    assert dev.state == "error-missing-block-c0"


def test_corrupted_block_fails_verification():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    with pytest.raises(SimulationError, match="verification failed"):
        session.run_part(0xC0, corrupt_block=5)
    assert dev.state == "error-verify-c0"


def test_disconnect_mid_part_and_resume():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    with pytest.raises(ConnectionError):
        session.run_part(0xA0, disconnect_after_block=10)
    assert dev.disconnected
    dev.connect()
    session.run_part(0xA0)
    assert dev.part_state[0xA0] == "complete"


def test_erase_must_precede_blocks():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    data = pkg.part(0xC0)[:BLOCK_DATA]
    with pytest.raises(SimulationError, match="erase for tag"):
        dev.feed(boot_packet_block(0xC0, 0, data))


def test_erase_and_finish_are_the_same_bytes_and_state_decides():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    assert boot_packet_erase(0xB0) == boot_packet_finish(0xB0)
    dev.feed(boot_packet_erase(0xB0))  # idle → erase
    assert dev.part_state[0xB0] == "erased"
    count = StockPackage.block_count(len(pkg.part(0xB0)))
    for i in range(count):
        chunk = pkg.part(0xB0)[i * BLOCK_DATA:(i + 1) * BLOCK_DATA]
        dev.feed(boot_packet_block(0xB0, i, chunk))
    dev.feed(boot_packet_finish(0xB0), pkg)  # receiving → finish+verify
    assert dev.part_state[0xB0] == "complete"
