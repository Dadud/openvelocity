"""Our own look for the wheel's screen: files that read back, and a picture for every value the program can send."""
import importlib.util
from io import BytesIO
from pathlib import Path

import pytest

pytest.importorskip("PIL.Image")
from PIL import Image  # noqa: E402

from openvelocity import dashboard, dgus_catalog, dgus_icl  # noqa: E402
from openvelocity.config import resolve_archive  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def picture(color, size=(40, 30)):
    out = BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG", quality=85, subsampling=0, optimize=True)
    return out.getvalue(), *size


def test_the_check_number_is_the_published_one():
    assert dashboard.crc16(b"123456789") == 0x4B37


def test_a_library_reads_back_and_keeps_to_the_makers_layout():
    given = {0: picture("red"), 1: picture("blue", (41, 33)), 5: picture("green", (100, 7))}
    data = dashboard.encode_library(given)
    found = dgus_icl.catalog(data)
    assert [e["id"] for e in found["entries"]] == [0, 1, 5] and found["slot_count"] == 6
    assert int.from_bytes(data[6:8], "little") == dashboard.crc16(data[8:])
    for e in found["entries"]:
        assert e["offset"] % 4 == 0 and (e["jpeg_offset"] + e["raw_u16"]) % 4 == 0 and 8 <= e["trailing_zero_bytes"] < 12
        assert dgus_icl.normalize_jpeg(data[e["jpeg_offset"]:e["end_offset"]]) == given[e["id"]][0]


def test_progressive_pictures_are_refused():
    out = BytesIO()
    Image.new("RGB", (40, 30), "red").save(out, "JPEG", progressive=True)
    with pytest.raises(ValueError, match="baseline"):
        dashboard.encode_library({0: (out.getvalue(), 40, 30)})


def test_the_makers_own_files_come_back_byte_for_byte(tmp_path, monkeypatch):
    """Takes the files apart, puts them together with our code, and compares. Needs the owner's archive."""
    try:
        archive = Path(resolve_archive())
        show = (archive / "firmware" / "14ShowFile.bin").read_bytes()
        dll = next(archive.rglob("VelocityOneTuner.dll"))
    except (OSError, StopIteration, ValueError):
        pytest.skip("needs the private archive")
    pages = [[show[c["offset"]:c["offset"] + 32] for c in p["controls"]] for p in dgus_catalog.parse_show(show)["pages"]]
    assert dashboard.encode_show(show, pages) == show
    pytest.importorskip("dnfile")
    from openvelocity import tuner_assets
    monkeypatch.setattr("sys.argv", ["tuner_assets", str(dll), str(tmp_path / "assets")])
    tuner_assets.main()
    data = (tmp_path / "assets" / "16_bg.icl").read_bytes()
    entries = dgus_icl.catalog(data)["entries"]
    assert data == dashboard.encode_library({
        e["id"]: (dgus_icl.normalize_jpeg(data[e["jpeg_offset"]:e["end_offset"]]), e["width"], e["height"]) for e in entries})


@pytest.fixture(scope="module")
def skin():
    spec = importlib.util.spec_from_file_location("build_skin", ROOT / "tools/dashboard/build_skin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not module.FONTS.is_dir():
        pytest.skip("needs the font Inter")
    return module, *module.design()


def test_every_value_the_program_sends_has_a_picture(skin):
    _, pictures, pages = skin
    sent = {0x1311: (2101, 2192), **dict.fromkeys((0x1312, 0x1313, 0x1314), (62, 161)), **{0x1035 + i: (25, 28) for i in range(10)},
            0x1336: (208, 211), 0x1386: (0, 10), **dict.fromkeys((0x1467, 0x1468, 0x1469, 0x146A), (0, 100)), 0x1F80: (0, 0)}
    show = dgus_catalog.parse_show(dashboard.encode_show(b"\x14DGUS_2\x10" + bytes(8), [pages[p] for p in sorted(pages)]),
                                   include_details=True)
    seen = set()
    for page in show["pages"]:
        assert page["controls"][0]["vp"] == 0x1F80, "the background comes first"
        for c in page["controls"]:
            d = c["details"]
            if c["type"] == 0:
                seen.add(c["vp"])
                low, high = d["icon_bounds"]
                assert tuple(d["value_bounds_raw"]) == sent[c["vp"]] and high - low == sent[c["vp"]][1] - sent[c["vp"]][0]
                wide, tall = pictures[low].size
                assert all(pictures[n].size == (wide, tall) for n in range(low, high + 1)) and d["icon_library"] == 48
                assert d["origin"][0] + wide <= 854 and d["origin"][1] + tall <= 480
    assert seen == set(sent)


def test_moving_parts_leave_no_edge_on_their_background(skin):
    """A part at rest must look the same as the page under it, along its border."""
    module, pictures, _ = skin
    back, middle = pictures[0], pictures[1 + 46]
    box = module.ARC_BOX
    under = back.crop(box)
    wide, tall = middle.size
    for x, y in [(x, y) for x in range(0, wide, 7) for y in (0, tall - 1)] + [(x, y) for y in range(0, tall, 5) for x in (0, wide - 1)]:
        assert max(abs(a - b) for a, b in zip(middle.getpixel((x, y)), under.getpixel((x, y)))) <= 6, (x, y)
