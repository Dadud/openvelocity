"""Linux sysfs lookup on a fake tree, and hidraw reading on a FIFO."""

import os
import sys

import pytest

from openvelocity import devices, hid_linux, wheel, wheel_info
from test_race_reports import controls_report, state_report

# Joystick, report 1 with 56 data bytes and report 2 with 8.
DESCRIPTOR = bytes.fromhex("05010904a1018501150026ff00750895388102850295088102c0")


def test_descriptor_usage_and_length():
    assert hid_linux.parse_descriptor(DESCRIPTOR) == {"usage_page": 1, "usage": 4, "input_length": 57,
                                                     "output_length": 0, "feature_length": 0}


@pytest.mark.parametrize("data", [b"", b"\x05", b"\xfe\x00\x00", b"\xb4"])
def test_bad_descriptors_are_rejected(data):
    with pytest.raises(ValueError):
        hid_linux.parse_descriptor(data)


@pytest.fixture
def sysfs(tmp_path, monkeypatch):
    """Fake sysfs. Plain folders stand in for the `device` link, so they work on Windows."""
    def add(name, pid="7077"):
        node = tmp_path / "usb" / name / "device"
        node.mkdir(parents=True)
        (node / "uevent").write_text(f"HID_ID=0003:000010F5:0000{pid}\nHID_NAME=Race\nHID_UNIQ=SECRET123\n")
        (node / "report_descriptor").write_bytes(DESCRIPTOR)
        (tmp_path / "usb" / "bcdDevice").write_text("0192\n")
    monkeypatch.setattr(hid_linux, "SYSFS", tmp_path / "usb")
    monkeypatch.setattr(wheel, "_platform", lambda: hid_linux)
    return add


def test_finds_the_wheel_and_ignores_others(sysfs):
    sysfs("hidraw3")
    sysfs("hidraw4", pid="1234")
    found = wheel.find_wheel()
    assert (found.base_version, found.input_length) == ("1.92", 57)
    assert wheel.usb_modes() == ["normal"]


def test_enumeration_never_shows_the_serial(sysfs, monkeypatch):
    sysfs("hidraw3")
    monkeypatch.setattr(devices.sys, "platform", "linux")
    result = devices.enumerate_velocityone()
    assert devices.velocityone_present(result) and "SECRET" not in str(result)


def test_no_wheel_on_linux_is_not_an_error(sysfs, monkeypatch):
    monkeypatch.setattr(devices.sys, "platform", "linux")
    info = wheel_info.collect()
    assert info["present"] is False and "no VelocityOne" in info["problem"]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="needs Linux select on a FIFO")
def test_reads_reports_and_timeouts(tmp_path):
    path = tmp_path / "hidraw0"
    os.mkfifo(path)
    keep = os.open(path, os.O_RDWR)
    try:
        reports = hid_linux.read_reports(str(path), 57, timeout_ms=20)
        assert next(reports)[1] is None
        for sent in (controls_report(), state_report()):
            os.write(keep, sent)
            assert next(reports)[1] == sent
        reports.close()
    finally:
        os.close(keep)
