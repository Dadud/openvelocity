"""Fault-matrix tests for the offline updater simulator (P0, decision-aligned)."""
import pytest

from openvelocity.updater_sim import (
    BLOCK_DATA, BootDevice, MIN_PACKAGE_LEN, PackageError, SimulationError,
    StockPackage, UpdateSession,
)


def make_package(size=0x6E218, variant="pc") -> StockPackage:
    """A deterministic fake package with the exact stock geometry."""
    body = bytes((i * 13 + 5) % 256 for i in range(size))
    return StockPackage(body, variant)


def test_happy_path_completes_and_flash_matches():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.run()
    assert dev.is_complete()
    assert dev.state == "boot"
    # every flashed byte equals the package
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


def test_missing_block_is_detected_at_finish():
    pkg = make_package()
    dev = BootDevice()
    session = UpdateSession(dev, pkg)
    session.arm()
    session.device.erase(0xC0)
    count = StockPackage.block_count(len(pkg.part(0xC0)))
    for i in range(count):
        if i == 3:
            continue  # dropped block, stock app cannot notice
        data = pkg.part(0xC0)[i * BLOCK_DATA:(i + 1) * BLOCK_DATA]
        dev.write_block(0xC0, i, data)
    with pytest.raises(SimulationError, match="missing block 3"):
        dev.finish_part(0xC0, pkg)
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
        dev.write_block(0xC0, 0, data)
