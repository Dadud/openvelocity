import json

from openvelocity.cli import main


def test_manifest_verify_clean_exit0(synthetic_archive, capsys):
    root, counts = synthetic_archive
    # fixture intentionally contains a mismatch + missing; verify reports them and exits 1
    rc = main(["--archive", str(root), "manifest", "verify"])
    assert rc == 1
    out = capsys.readouterr().out
    assert "mismatch: 1" in out and "missing: 1" in out


def test_manifest_json_output(synthetic_archive, capsys):
    root, _ = synthetic_archive
    rc = main(["--archive", str(root), "--json", "manifest", "json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["components"]["base_system"]["version"]["rendered"] == "1.92"


def test_capture_decode_json(capsys, tmp_path):
    cap = tmp_path / "cap.jsonl"
    frame1 = (b"\x06" + bytes(range(0x11, 0x21))).hex()
    cap.write_text(
        json.dumps({"dir": "in", "data": frame1, "ts": 1.0, "note": "t"}) + "\n"
        + '{"dir":"out","data":"0400"}\n'
    )
    rc = main(["--json", "capture", "decode", str(cap)])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["frames"] == 2
    assert data["frames"][0]["report_id_guess"] == 0x06
    assert data["parse_errors"] == 0


def test_doctor_reports_unusable_archive(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr("openvelocity.health.wheel_checks", lambda wait_s: [])
    rc = main(["--archive", str(tmp_path / "does-not-exist"), "--json", "doctor"])
    assert rc == 1
    data = json.loads(capsys.readouterr().out)
    archive = next(c for c in data["checks"] if c["name"] == "archive")
    assert archive["status"] == "fail" and "not found" in archive["detail"]


def test_inspect_json(capsys, synthetic_archive):
    root, _ = synthetic_archive
    f = root / "firmware" / "VelocityOneTuner_Firmware.bin"
    rc = main(["--json", "inspect", str(f)])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["arm_vector_candidate"] is None
    assert data["riscv_trampoline"] is None
    assert data["entropy_total"] > 0
