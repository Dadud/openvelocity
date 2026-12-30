"""Shared fixtures: synthetic archives and captures. No vendor binaries in tests."""

import hashlib

import pytest


def _write_with_hashes(fw_dir, name, data):
    (fw_dir / name).write_bytes(data)
    return {
        "md5": hashlib.md5(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }


@pytest.fixture
def synthetic_archive(tmp_path):
    """Build a miniature archive in the real MANIFEST.txt format, plus mismatch
    and missing cases. Returns (archive_path, expected_counts)."""
    root = tmp_path / "archive"
    fw = root / "firmware"
    fw.mkdir(parents=True)

    fw_main = bytes(range(256)) * 4  # 1024 bytes, known content
    dgus = b"\x14DGUS_2\x10" + bytes.fromhex("08 00 10 00 aa bb cc dd".replace(" ", "")) * 3

    written = {}
    written["VelocityOneTuner_Firmware.bin"] = _write_with_hashes(fw, "VelocityOneTuner_Firmware.bin", fw_main)
    written["VelocityOneTuner_Firmware_Version.bin"] = _write_with_hashes(
        fw, "VelocityOneTuner_Firmware_Version.bin", b"192\r\n"
    )
    written["VelocityOneTuner_Firmware_MD5.bin"] = _write_with_hashes(
        fw, "VelocityOneTuner_Firmware_MD5.bin", hashlib.md5(fw_main).hexdigest().upper().encode()
    )
    written["14ShowFile.bin"] = _write_with_hashes(fw, "14ShowFile.bin", dgus)
    # manifest entry for a file that will NOT exist on disk
    written["VelocityOneTuner_Shift_Firmware.bin"] = {
        "md5": "0" * 32,
        "sha256": "1" * 64,
        "size": 39428,
    }

    lines = ["# Manifest — synthetic fixture", "# MD5 / SHA256 / size / file", ""]
    for name, h in written.items():
        lines.append(f"{h['md5']}  {h['sha256']}  {h['size']:>9}  {name}")
    (root / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # corrupt one on-disk file AFTER manifest generation -> mismatch
    (fw / "VelocityOneTuner_Firmware_MD5.bin").write_bytes(b"DEADBEEF")

    return root, {"verified": 3, "mismatch": 1, "missing": 1}
