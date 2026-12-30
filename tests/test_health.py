import pytest

from openvelocity import health, race_reports, wheel
from openvelocity.cli import main
from test_race_reports import state_report


@pytest.fixture
def connected(monkeypatch):
    monkeypatch.setattr(wheel, "usb_modes", lambda: ["normal"])
    monkeypatch.setattr(wheel, "find_wheel", lambda: wheel.Wheel("p", 0x7077, "1.92", 57))
    monkeypatch.setattr(wheel, "read_state", lambda w, wait_s: race_reports.decode_state(state_report()))


@pytest.fixture
def no_archive(monkeypatch, tmp_path):
    missing = str(tmp_path / "none")
    monkeypatch.setattr(health.config, "DEFAULT_ARCHIVE", missing)
    monkeypatch.setattr(health.config, "resolve_archive", lambda flag: flag or missing)


def statuses(report):
    return {c["name"]: c["status"] for c in report["checks"]}


def test_healthy_wheel_without_an_archive(connected, no_archive, capsys):
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "[skip] archive" in out and out.rstrip().endswith("healthy")


def test_configured_archive_must_work(connected, no_archive, synthetic_archive, tmp_path):
    assert statuses(health.run(str(tmp_path / "typo")))["archive"] == "fail"
    assert statuses(health.run(str(synthetic_archive[0])))["archive"] == "fail"  # has a mismatch


def test_boot_mode_fails_without_reading(monkeypatch):
    monkeypatch.setattr(wheel, "usb_modes", lambda: ["boot"])
    monkeypatch.setattr(wheel, "find_wheel", lambda: pytest.fail("must not read a wheel in boot mode"))
    assert health.wheel_checks()[0]["status"] == "fail"


def test_missing_wheel_fails(monkeypatch, no_archive):
    def missing():
        raise wheel.WheelError("no VelocityOne Race found")

    monkeypatch.setattr(wheel, "usb_modes", lambda: [])
    monkeypatch.setattr(wheel, "find_wheel", missing)
    assert health.run()["ok"] is False


def test_silent_wheel_and_version_mismatch_warn(connected, no_archive, monkeypatch):
    monkeypatch.setattr(wheel, "find_wheel", lambda: wheel.Wheel("p", 0x7077, "1.91", 57))
    assert statuses(health.run())["versions"] == "warn"
    monkeypatch.setattr(wheel, "read_state", lambda w, wait_s: None)
    report = health.run()
    assert statuses(report)["input"] == "warn" and report["ok"]
