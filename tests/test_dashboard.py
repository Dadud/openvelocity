import struct

from openvelocity import dashboard, dgus_catalog

SHOW_TEMPLATE = b'\x14DGUS_2\x10' + b'\x00' * 8
ICL_TEMPLATE = b'DGUS_3' + b'\xc7\xd6' + b'\x00\x00\x00\x00' + b'\x04' + b'\x00\x00' + b'\x00'
JPEG = bytes.fromhex('ffd8ffe000104a4649460001010000010001ffd9')


def test_icon_and_text_records_mirror_observed_layouts():
    icon = dashboard.icon_record(0x1999, (1, 1), (1, 1), (1999, 1999), 16)
    assert icon[:8] == bytes.fromhex('5a00ffff000a1999')
    assert icon[8:21] == struct.pack('>HHHHHHB', 1, 1, 1, 1, 1999, 1999, 16)
    text = dashboard.text_record(0x100a, (19, 122), 0xff26, (19, 122, 415, 178), 10)
    assert text == bytes.fromhex('5a11ffff000d100a0013007aff260013007a019f00b2'
                                 '000a0000383801000000')


def test_numeric_record_carries_font_fields():
    rec = dashboard.numeric_record(0x112f, (189, 216), 0xffff, 0, 32)
    assert rec[:16] == bytes.fromhex('5a10ffff000d112f00bd00d8ffff0020')
    assert rec[16:18] == b'\x00\x03' and len(rec) == 32


def test_show_round_trips_through_the_repository_parser():
    page = [dashboard.icon_record(0x1999, (1, 1), (0, 1), (0, 0), 16),
            dashboard.text_record(0x1400, (40, 400), 0xffff, (40, 400, 300, 440), 8)]
    show = dashboard.encode_show(SHOW_TEMPLATE, [page])
    parsed = dgus_catalog.parse_show(show, include_details=True)
    assert parsed['group_count'] == 1 and parsed['control_count'] == 2
    assert parsed['pages'][0]['controls'][0]['details']['icon_library'] == 16
    assert parsed['pages'][0]['controls'][1]['details']['text_length_bytes'] == 8
    init = dashboard.encode_init({0x1400: b'HELLO OV'})
    joined = dgus_catalog.text_defaults(parsed, init)
    assert joined[0]['ascii_preview'] == 'HELLO OV'
    assert dgus_catalog.parse_initialization(init)['nonzero_words']


def test_show_rejects_bad_templates_and_empty_pages():
    for template, pages in [(SHOW_TEMPLATE, []), (b'nope' + b'\x00' * 12, [[b'\x00' * 32]])]:
        try:
            dashboard.encode_show(template, pages)
        except ValueError:
            continue
        raise AssertionError('expected rejection')


def test_init_bounds_reject_out_of_window_and_overlapping_vps():
    for vp in (0x800, 0x10000):
        try:
            dashboard.encode_init({vp: b'x'})
        except ValueError:
            continue
        raise AssertionError('expected rejection')
    try:
        dashboard.encode_init({0x1400: b'OV READY', 0x1401: b'\x00\x58'})
    except ValueError as exc:
        assert 'overlap' in str(exc)
    else:
        raise AssertionError('expected overlap rejection')


def test_icl_round_trips_with_exact_dimensions():
    icl = dashboard.encode_icl(ICL_TEMPLATE, JPEG, 120, 36)
    assert icl[8:12] == struct.pack('>I', len(icl) - 8)
    parsed = __import__('openvelocity.dgus_icl', fromlist=['catalog']).catalog(icl)
    assert parsed['slot_count'] == 1
    assert parsed['entries'][0]['width'] == 120
    assert parsed['entries'][0]['height'] == 36
    assert parsed['entries'][0]['trailing_zero_bytes'] == 0
