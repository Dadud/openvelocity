import struct

import pytest

from openvelocity import dgus_catalog


def sample():
    data = bytearray(0x4000 + 64 + 4)
    data[:8] = b"\x14DGUS_2\x10"
    struct.pack_into(">H", data, 8, 2)
    struct.pack_into(">BBHBBH", data, 16, 1, 0, 0x4000, 1, 0, 0x4020)
    struct.pack_into(">BBHHH", data, 0x4000, 0x5a, 0x10, 0xffff, 8, 0x1234)
    struct.pack_into(">BBHHH", data, 0x4020, 0x5a, 0x11, 0x2100, 10, 0x1236)
    return data


def test_catalog_recovers_page_directory_and_control_header():
    result = dgus_catalog.parse_show(sample())
    assert result["control_count"] == 2
    assert result["trailing_bytes"] == 4
    assert result["pages"][1]["controls"][0] == {
        "offset": 0x4020, "type": 0x11, "sp": 0x2100, "description_words": 10, "vp": 0x1236}


@pytest.mark.parametrize("offset, byte", [(8, 255), (17, 1), (23, 1), (0x4020, 0)])
def test_invalid_directory_or_record_is_not_guessed(offset, byte):
    data = sample()
    data[offset] = byte
    with pytest.raises(ValueError):
        dgus_catalog.parse_show(data)


def test_known_types_resolve_geometry_and_references():
    data = sample()
    struct.pack_into(">HHH", data, 0x4008, 30, 42, 0x1234)
    struct.pack_into(">HHH4HH", data, 0x4028, 16, 20, 0x5555, 1, 2, 127, 63, 12)
    data[0x4038:0x403c] = bytes([1, 2, 8, 16])
    pages = dgus_catalog.parse_show(data, include_details=True)["pages"]
    assert pages[0]["controls"][0]["details"]["origin"] == [30, 42]
    text = pages[1]["controls"][0]["details"]
    assert text["box"] == [1, 2, 127, 63]
    assert text["text_length_bytes"] == 12
    assert text["font_ids"] == [1, 2]


def test_variable_icon_details_keep_asset_reference():
    data = sample()
    data[0x4001] = 0
    struct.pack_into(">6HB", data, 0x4008, 20, 44, 0, 10, 120, 130, 7)
    icon = dgus_catalog.parse_show(data, include_details=True)["pages"][0]["controls"][0]["details"]
    assert icon == {"origin": [20, 44], "value_bounds_raw": [0, 10], "icon_bounds": [120, 130], "icon_library": 7}


def test_initialization_map_does_not_treat_trailer_as_variable():
    data = bytearray(0x20004)
    data[0x2004:0x2006] = b"\x01\x02"
    data[-4:] = b"tail"
    result = dgus_catalog.parse_initialization(data)
    assert result["nonzero_words"] == [{"vp": 0x1002, "value": 0x0102}]
    assert result["trailing_bytes"] == 4
