"""The drawn screen, with made-up pages and pictures. Nothing of the maker's is needed."""
from io import BytesIO
import struct

import pytest

from openvelocity import dashboard
from openvelocity.vwheel.screen import Pages, icon_for, number_text

pytest.importorskip("PIL.Image")
from PIL import Image  # noqa: E402

SHOW = b"\x14DGUS_2\x10" + bytes(8)
ICL = b"DGUS_3\xc7\xd6" + bytes(4) + b"\x04" + bytes(3)
RED, BLUE = (250, 0, 0), (0, 0, 250)


def library(size, color, hole=None) -> bytes:
    picture = Image.new("RGB", size, color)
    if hole:
        picture.paste(hole, (8, 8, size[0], size[1]))
    out = BytesIO()
    picture.save(out, "JPEG", quality=100, subsampling=0)
    return dashboard.encode_icl(ICL, out.getvalue(), *size)


def number(vp, whole, decimals, kind, align=0):
    return struct.pack(">BBHHHHHHBB5B", 0x5A, 0x10, 0xFFFF, 13, vp, 100, 100, 0xFFFF, 0, 20, align, whole, decimals, kind, 0) + bytes(11)


def pages(*controls, start=None, icons=None) -> Pages:
    return Pages(dashboard.encode_show(SHOW, [list(controls)]), dashboard.encode_init(start or {0x1F00: b"x"}),
                 {16: library((854, 480), BLUE), 23: icons or library((40, 40), RED)})


@pytest.mark.parametrize("value,kind,whole,decimals,text", [
    (900, 0, 4, 0, "900"), (0, 0, 3, 0, "0"), (0xFFFF, 0, 3, 0, "-1"), (1234, 0, 2, 2, "12.34"), (5, 0, 2, 2, "0.05"),
    (900 << 16 | 1000, 1, 6, 0, "983400"), (900, 1, 6, 0, "900"), (0xFFFFFFFF, 1, 3, 0, "-1")])
def test_numbers_as_the_maker_describes_them(value, kind, whole, decimals, text):
    assert number_text(value, kind, whole, decimals) == text


def test_a_kind_of_number_nobody_modelled_stops():
    with pytest.raises(ValueError):
        number_text(1, 4, 3, 0)


def test_a_long_number_takes_two_words():
    """What our dash got wrong: 900 in the first word is not 900 (EV-247)."""
    p = pages(number(0x130B, 6, 0, 1), start={0x130B: bytes((0, 0, 3, 0xE8))})
    assert p.draw(0, {}).shown == ["text '1000'"]
    assert p.draw(0, {0x130B: 900}).shown == ["text '983400'"]
    assert p.draw(0, {0x130B: 0, 0x130C: 900}).shown == ["text '900'"]


def test_an_icon_follows_its_value_and_disappears_outside_it():
    assert [icon_for(v, [5, 7], [20, 22]) for v in (4, 5, 7, 8)] == [None, 20, 22, None]
    p = pages(dashboard.icon_record(0x1200, (100, 50), (0, 0), (0, 0), 23), start={0x1200: b"\0\1"})
    assert p.draw(0, {}).image.getpixel((120, 70))[2] > 200             # the start file says 1: nothing there
    opaque = p.draw(0, {0x1200: 0})
    assert opaque.shown == ["picture 23:0"] and not opaque.missing


def test_only_the_corner_color_is_see_through():
    record = bytearray(dashboard.icon_record(0x1200, (100, 50), (0, 0), (0, 0), 23))
    record[0x15] = 0
    icons = library((40, 40), RED, hole=(0, 250, 0))
    image = pages(bytes(record), icons=icons).draw(0, {}).image
    assert image.getpixel((101, 51))[2] > 200 and image.getpixel((125, 75))[1] > 200
    record[0x15] = 1
    assert pages(bytes(record), icons=icons).draw(0, {}).image.getpixel((101, 51))[0] > 200


def test_what_cannot_be_drawn_is_reported():
    p = pages(dashboard.icon_record(0x1200, (0, 0), (0, 9), (0, 9), 23), dashboard.icon_record(0x1201, (0, 0), (0, 0), (0, 0), 7),
              b"\x5a\x02" + dashboard.icon_record(0x1202, (0, 0), (0, 0), (0, 0), 23)[2:])
    assert p.draw(0, {0x1200: 3}).missing == ["picture 23:3", "picture 7:0", "control 0x2 at 0x1202"]
    assert p.draw(9, {}).missing == ["page 9"]
