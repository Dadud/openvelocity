"""Wheel lookup and heartbeat reading, on a fake platform layer."""

import pytest

from openvelocity import wheel
from test_race_reports import controls_report, state_report


class FakeHid:
    def __init__(self, reports=(), lengths=(57,), pids=(0x7077,)):
        self.reports, self.lengths, self.pids, self.closed = reports, lengths, pids, False

    def hid_device_paths(self, vid, pid):
        return [f"p{i}" for i in range(len(self.lengths))] if pid in self.pids else []

    def query_caps(self, path):
        return {"attributes": {"version_number": 0x0192},
                "caps": {"usage_page": "0x0001 (Generic Desktop)", "usage": "0x0004",
                         "input_report_byte_length": self.lengths[int(path[1:])]}}

    def read_reports(self, path, size, timeout_ms):
        try:
            for i, report in enumerate(self.reports):
                if isinstance(report, OSError):
                    raise report
                yield float(i), report
        finally:
            self.closed = True


@pytest.fixture
def fake(monkeypatch):
    def install(**kwargs):
        hid = FakeHid(**kwargs)
        monkeypatch.setattr(wheel, "_platform", lambda: hid)
        return hid
    return install


def test_finds_wheel_without_exposing_its_path(fake):
    fake()
    found = wheel.find_wheel()
    assert found.base_version == "1.92" and "p0" not in repr(found)


@pytest.mark.parametrize("lengths, message", [((), "no VelocityOne"), ((57, 57), "found 2"), ((64,), "length 64")])
def test_refuses_missing_ambiguous_or_unknown_wheels(fake, lengths, message):
    fake(lengths=lengths)
    with pytest.raises(wheel.WheelError, match=message):
        wheel.find_wheel()


def test_boot_mode_is_reported(fake):
    fake(pids=(0x7078,))
    assert wheel.usb_modes() == ["boot"]


def test_read_state_skips_other_reports_and_closes_the_device(fake):
    hid = fake(reports=(None, controls_report(), state_report(), None))
    assert wheel.read_state(wheel.find_wheel()).pedals_version == "1.04"
    assert hid.closed


def test_read_state_gives_up(fake):
    hid = fake(reports=(None,) * 10)
    assert wheel.read_state(wheel.find_wheel(), wait_s=3) is None
    assert hid.closed


def test_read_errors_become_wheel_errors(fake):
    fake(reports=(OSError(5, "gone"),))
    with pytest.raises(wheel.WheelError, match="gone"):
        list(wheel.read_reports(wheel.find_wheel()))


def test_other_platforms_get_a_clear_message(monkeypatch):
    monkeypatch.setattr(wheel.sys, "platform", "darwin")
    with pytest.raises(wheel.WheelError, match="needs Windows or Linux"):
        wheel.find_wheel()
