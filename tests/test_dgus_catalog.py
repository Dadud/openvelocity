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


@pytest.mark.parametrize('kind, payload, expected', [
    (2, '0000 0064 0014 00c8 0007 0030 0001 1700',
     {'icon_id': 7, 'axis': 'vertical', 'travel_endpoints_raw': [20, 200], 'icon_library': 23}),
    (4, '0005 0008 0a17 0002',
     {'picture_bounds': [5, 8], 'frame_ms': 80, 'picture_library': 23, 'end_picture_raw': 2}),
    (5, '0003 0004 0005 0069 0050 0000 0064 0000 02d0 0017',
     {'icon_id': 3, 'icon_center': [4, 5], 'page_center': [105, 80],
      'angle_endpoints_half_degrees': [0, 720], 'icon_library': 23}),
])
def test_uncommon_display_controls(kind, payload, expected):
    data = sample()
    data[0x4001] = kind
    raw = bytes.fromhex(payload)
    data[0x4008:0x4008+len(raw)] = raw
    detail = dgus_catalog.parse_show(data, include_details=True)['pages'][0]['controls'][0]['details']
    assert all(detail[k] == v for k, v in expected.items())


@pytest.mark.parametrize('terminal_padding, expected_groups', [(0xff, 3), (0, 2)])
def test_last_directory_entry_needs_both_offset_and_erased_terminator(terminal_padding, expected_groups):
    data = sample()[:0x4040] + bytearray(64)
    struct.pack_into('>BBHBBH', data, 24, 1, 0, 0x4040, 0, 0, 0x4060)
    struct.pack_into('>BBHHH', data, 0x4040, 0x5a, 0x02, 0xffff, 9, 0x1300)
    data[0x4060:] = bytes([terminal_padding]) * 32
    result = dgus_catalog.parse_show(data)
    assert result['group_count'] == result['control_count'] == expected_groups
    assert result['trailing_bytes'] == (32 if expected_groups == 3 else 64)


def test_catalog_recognizes_only_exact_terminal_directory_fill():
    data = sample()[:0x4040] + bytearray(32)
    struct.pack_into('>H', data, 8, 1)
    data[24:0x4000] = struct.pack('>BBH', 0, 0, 0x4040) * ((0x4000 - 24) // 4)
    data[0x4040:] = b'\xff' * 32
    expected = {'offset': 24, 'entry_count': (0x4000 - 24) // 4, 'target_offset': 0x4040}
    assert dgus_catalog.parse_show(data)['terminal_directory_fill'] == expected
    data[0x3ffe] ^= 1
    assert dgus_catalog.parse_show(data)['terminal_directory_fill'] is None


def test_text_defaults_use_word_addresses_and_preserve_bytes_after_nul():
    show = sample()
    struct.pack_into('>H', show, 0x4020 + 22, 4)
    init = bytearray(0x20004)
    init[0x246c:0x2470] = b'A\x00\xffB'
    parsed = dgus_catalog.parse_show(show, include_details=True)
    assert dgus_catalog.text_defaults(parsed, init) == [
        {'vp': 0x1236, 'length_bytes': 4, 'initial_hex': '4100ff42', 'ascii_preview': 'A',
         'control_offsets': [0x4020]}]


def test_text_default_does_not_read_reserved_words_or_trailer():
    show = sample()
    struct.pack_into('>HH', show, 0x4020 + 4, 10, 0xffff)
    struct.pack_into('>H', show, 0x4020 + 22, 4)
    parsed = dgus_catalog.parse_show(show, include_details=True)
    result = dgus_catalog.text_defaults(parsed, bytes(0x20004))
    assert result[0]['initial_hex'] is None
    assert result[0]['ascii_preview'] is None


def test_sp_initializers_distinguish_zero_nonzero_and_outside_window():
    show = sample()
    struct.pack_into('>H', show, 0x4002, 0x2200)
    init = bytearray(0x20004)
    init[0x440f] = 1
    show = dgus_catalog.parse_show(show)
    assert dgus_catalog.sp_initializers(show, init) == [
        {'sp': 0x2100, 'description_words': 10, 'state': 'zero', 'control_offsets': [0x4020]},
        {'sp': 0x2200, 'description_words': 8, 'state': 'nonzero', 'control_offsets': [0x4000]}]
    show['pages'][0]['controls'][0]['sp'] = 0xfffe
    assert dgus_catalog.sp_initializers(show, init)[-1]['state'] == 'out-of-window'
    show['pages'][0]['controls'][0]['sp'] = 0xffff
    assert len(dgus_catalog.sp_initializers(show, init)) == 1


def test_initialization_map_does_not_treat_trailer_as_variable():
    data = bytearray(0x20004)
    data[0x2004:0x2006] = b"\x01\x02"
    data[-4:] = b"tail"
    result = dgus_catalog.parse_initialization(data)
    assert result["nonzero_words"] == [{"vp": 0x1002, "value": 0x0102}]
    assert result["trailing_bytes"] == 4
