import hashlib

from openvelocity import inventory


def test_manifest_verify_ok_branch(synthetic_archive):
    root, counts = synthetic_archive
    report = inventory.verify_archive(root)
    assert report["ok"] is False  # fixture intentionally has a mismatch + a missing file
    assert len(report["verified"]) == counts["verified"]
    assert len(report["mismatch"]) == counts["mismatch"]
    assert report["mismatch"][0]["fields"] == ["md5", "sha256", "size"]
    assert len(report["missing"]) == counts["missing"]
    assert report["missing"][0] == "VelocityOneTuner_Shift_Firmware.bin"


def test_manifest_verify_clean(tmp_path):
    """A fully consistent synthetic archive verifies clean."""
    root = tmp_path / "clean"
    fw = root / "firmware"
    fw.mkdir(parents=True)
    data = b"hello archive"
    (fw / "14ShowFile.bin").write_bytes(data)
    lines = [
        "# synthetic",
        f"{hashlib.md5(data).hexdigest()}  {hashlib.sha256(data).hexdigest()}  {len(data):>9}  14ShowFile.bin",
    ]
    (root / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = inventory.verify_archive(root)
    assert report["ok"] is True
    assert report["verified"] == ["14ShowFile.bin"]


def test_manifest_parse_error(tmp_path):
    root = tmp_path / "bad"
    (root / "firmware").mkdir(parents=True)
    (root / "MANIFEST.txt").write_text("garbage line\n", encoding="utf-8")
    entries, errors = inventory.load_manifest(root)
    assert entries == {}
    assert len(errors) == 1


def test_version_rendering():
    assert inventory._render_version("192\r\n") == "1.92"
    assert inventory._render_version("102") == "1.02"
    assert inventory._render_version("014") == "0.14"
    assert inventory._render_version("120") == "1.20"
    assert inventory._render_version("1.00") == "1.00"  # non-3-digit passes through
    assert inventory._render_version("19") == "19"


def test_read_versions_and_inventory(synthetic_archive):
    root, _ = synthetic_archive
    versions = inventory.read_versions(root)
    assert versions["base_system"]["raw"] == "192"
    assert versions["base_system"]["rendered"] == "1.92"
    inv = inventory.build_inventory(root)
    assert inv["components"]["base_system"]["version"]["rendered"] == "1.92"
    assert inv["components"]["base_system"]["md5_sidecar"]["present"] is True
    ps5 = inv["ps5_variant"]
    assert ps5 == []  # fixture has no ps5 entries


def test_sidecar_status(synthetic_archive):
    root, _ = synthetic_archive
    status = inventory.sidecar_status(root)
    # Firmware sidecar exists in fixture; pedals/shifter sidecars do not
    assert status["VelocityOneTuner_Firmware.bin"] is True
    assert status["VelocityOneTuner_Pedals_Firmware.bin"] is False
