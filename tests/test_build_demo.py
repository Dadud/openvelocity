"""The demo dashboard build, on synthetic format templates (no vendor files)."""

import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("PIL")

ROOT = Path(__file__).resolve().parents[1]
SHOW_TEMPLATE = b"\x14DGUS_2\x10" + bytes(8)
ICL_TEMPLATE = b"DGUS_3\xc7\xd6" + bytes(4) + b"\x04" + bytes(3)


@pytest.fixture
def build_demo():
    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "tools/dashboard/build_demo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def templates(tmp_path):
    archive, embedded = tmp_path / "archive", tmp_path / "embedded"
    (archive / "firmware").mkdir(parents=True)
    embedded.mkdir()
    (archive / "firmware" / "14ShowFile.bin").write_bytes(SHOW_TEMPLATE)
    (embedded / "16_bg.icl").write_bytes(ICL_TEMPLATE)
    return archive, embedded


def test_builds_from_the_configured_archive(build_demo, templates, tmp_path, monkeypatch):
    archive, embedded = templates
    monkeypatch.setenv("OPENVELOCITY_ARCHIVE", str(archive))
    out = tmp_path / "out"
    assert build_demo.main(["--embedded", str(embedded), "--out", str(out)]) == 0
    report = json.loads((out / "build-report.json").read_text())
    assert report["text_default"] == "OV READY"
    assert (out / "preview.png").is_file()


def test_archive_flag_wins_and_missing_archive_creates_nothing(build_demo, templates, tmp_path, monkeypatch):
    archive, embedded = templates
    monkeypatch.setenv("OPENVELOCITY_ARCHIVE", str(archive))
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="cannot read format template"):
        build_demo.main(["--archive", str(tmp_path / "none"), "--embedded", str(embedded), "--out", str(out)])
    assert not out.exists()


def test_existing_output_is_not_overwritten(build_demo, templates, tmp_path):
    archive, embedded = templates
    with pytest.raises(SystemExit):
        build_demo.main(["--archive", str(archive), "--embedded", str(embedded), "--out", str(tmp_path)])
