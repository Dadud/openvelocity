"""Skin preview on synthetic packages built with the repository's own encoders."""

import io
import struct

import pytest

pytest.importorskip("PIL")
from PIL import Image

from openvelocity import dashboard, skin_preview
from openvelocity.cli import main

SHOW = b"\x14DGUS_2\x10" + bytes(8)
ICL = b"DGUS_3\xc7\xd6" + bytes(4) + b"\x04" + bytes(3)
RED, WHITE = 0xF800, 0xFFFF


@pytest.fixture
def package(tmp_path):
    jpeg = io.BytesIO()
    Image.new("RGB", (854, 480), (0, 0, 200)).save(jpeg, "JPEG")
    pages = [
        [dashboard.icon_record(0x1999, (0, 0), (0, 1), (0, 0), 16),
         dashboard.text_record(0x1400, (48, 300), RED, (48, 300, 400, 380), 8),
         dashboard.numeric_record(0x1410, (500, 100), WHITE, 0, 32)],
        [dashboard.icon_record(0x1998, (0, 0), (5, 6), (0, 1), 16),
         dashboard.icon_record(0x1999, (0, 0), (0, 0), (7, 7), 23)],
    ]
    folder = tmp_path / "skin"
    folder.mkdir()
    (folder / "14ShowFile.bin").write_bytes(dashboard.encode_show(SHOW, pages))
    (folder / "22_Config.bin").write_bytes(
        dashboard.encode_init({0x1400: b"OV READY", 0x1410: struct.pack(">H", 88)}))
    (folder / "22_Config_MD5.bin").write_bytes(b"ignored")
    (folder / "16_bg.icl").write_bytes(dashboard.encode_icl(ICL, jpeg.getvalue(), 854, 480))
    return folder


def test_draws_background_text_and_number(package):
    image, notes = skin_preview.render(skin_preview.load(package))
    assert image.size == (854, 480) and notes == []
    assert image.getpixel((5, 5))[2] > 180
    reds = [p for _, p in image.crop((48, 300, 400, 380)).getcolors(99999) if p[0] > 200 and p[2] < 60]
    whites = [p for _, p in image.crop((500, 100, 640, 180)).getcolors(99999) if min(p) > 220]
    assert reds and whites


def test_hidden_and_missing_icons_are_reported(package):
    _, notes = skin_preview.render(skin_preview.load(package), 1)
    assert "hidden" in notes[0] and "icon 7 is not in library 23" in notes[1]


def test_value_mapping_supports_descending_ranges():
    assert skin_preview._map(0, 0, 100, 300, 100) == 300
    assert skin_preview._map(150, 0, 100, 300, 100) == 100
    assert skin_preview._map(3, 5, 5, 9, 9) == 9


def test_command_writes_an_image_and_never_overwrites(package, tmp_path, capsys):
    out = tmp_path / "page.png"
    assert main(["dash", "preview", str(package), "--out", str(out)]) == 0
    assert Image.open(out).size == (854, 480)
    before = out.read_bytes()
    assert main(["dash", "preview", str(package), "--out", str(out)]) == 2
    assert out.read_bytes() == before
    assert main(["dash", "preview", str(package), "--page", "9", "--out", str(tmp_path / "x.png")]) == 2
    assert "pages 0 to 1" in capsys.readouterr().err


def test_bad_folders_are_rejected(tmp_path, package):
    with pytest.raises(skin_preview.PreviewError, match="expected one"):
        skin_preview.load(tmp_path)
    (package / "14ShowFile.bin").write_bytes(b"nope")
    with pytest.raises(skin_preview.PreviewError, match="cannot read"):
        skin_preview.load(package)
