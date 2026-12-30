import json

import pytest

from openvelocity import race_reports, wheel, wheel_info
from openvelocity.cli import main
from test_race_reports import state_report

PNP = {"ok": True, "error": None, "devices": [
    {"usb": {"vid": "10F5", "pid": "7077", "interface": 0, "serial_masked": "***"}, "instance_id": "masked"}]}


@pytest.fixture
def connected(monkeypatch):
    monkeypatch.setattr(wheel_info.devices, "enumerate_velocityone", lambda mask: PNP)
    monkeypatch.setattr(wheel, "find_wheel", lambda: wheel.Wheel("secret-path", 0x7077, "1.92", 57))
    monkeypatch.setattr(wheel, "read_state", lambda w, wait_s: race_reports.decode_state(state_report()))


def test_json_reports_versions_without_the_device_path(connected, capsys):
    assert main(["--json", "info"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["versions"] == {"base": "1.92", "base_heartbeat": "1.92", "display": "1.20",
                                "pedals": "1.04", "shifter": None}
    assert data["state"]["active_slot"] == 2 and "secret-path" not in out


def test_text_marks_inferred_versions(connected, capsys):
    assert main(["info"]) == 0
    out = capsys.readouterr().out
    assert "1.04  (inferred)" in out and "shifter:  not reported" in out


def test_no_heartbeat_keeps_the_usb_version(connected, monkeypatch, capsys):
    monkeypatch.setattr(wheel, "read_state", lambda w, wait_s: None)
    assert main(["--json", "info"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["versions"]["base"] == "1.92" and "no status report" in data["problem"]


def test_missing_wheel_and_failed_enumeration(monkeypatch, capsys):
    def missing():
        raise wheel.WheelError("no VelocityOne Race found")

    monkeypatch.setattr(wheel, "find_wheel", missing)
    monkeypatch.setattr(wheel_info.devices, "enumerate_velocityone", lambda mask: {"ok": True, "devices": []})
    assert main(["info"]) == 0
    assert "not found" in capsys.readouterr().out
    monkeypatch.setattr(wheel_info.devices, "enumerate_velocityone",
                        lambda mask: {"ok": False, "devices": [], "error": "x"})
    assert main(["info"]) == 2
