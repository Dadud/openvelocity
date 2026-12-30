import struct

import pytest

from openvelocity import dgus_icl


def sample():
    data = bytearray(44)
    data[:6] = b'DGUS_3'
    struct.pack_into('>I', data, 8, len(data) - 8)
    struct.pack_into('>H', data, 13, 2)
    struct.pack_into('>III', data, 16, 28, 0, 0)
    struct.pack_into('>HHHI', data, 28, 120, 36, 2, 4)
    data[38:44] = bytes.fromhex('ffd8ff00ffd9')
    return data


def tailed_sample():
    data = bytearray(47)
    data[:6] = b'DGUS_3'
    struct.pack_into('>I', data, 8, len(data) - 8)
    struct.pack_into('>H', data, 13, 0)
    struct.pack_into('>I', data, 16, 28)
    struct.pack_into('>HHHI', data, 28, 120, 36, 2, 7)
    data[38:47] = bytes.fromhex('ffd8ff00ffd9000000')
    return data


def test_reads_sparse_slots_and_bounded_image_metadata():
    out = dgus_icl.catalog(sample())
    assert out['slot_count'] == 3
    assert out['entries'] == [{'id': 0, 'offset': 28, 'end_offset': 44, 'width': 120,
                               'height': 36, 'raw_u16': 2, 'raw_u32': 4, 'jpeg_offset': 38,
                               'trailing_zero_bytes': 0}]


def test_counts_zero_bytes_after_the_last_eoi():
    out = dgus_icl.catalog(tailed_sample())
    assert out['entries'][0]['trailing_zero_bytes'] == 3


@pytest.mark.parametrize('offset,value', [(11, 0), (19, 24), (23, 28), (40, 0)])
def test_rejects_bad_length_bad_table_alias_and_missing_marker(offset, value):
    data = sample()
    data[offset] = value
    with pytest.raises(ValueError):
        dgus_icl.catalog(data)


@pytest.mark.parametrize('field,extra', [(4, 1), (6, 1)])
def test_rejects_record_length_disagreeing_with_region(field, extra):
    data = sample()
    value = struct.unpack_from('>H', data, 28 + field)[0] + extra
    struct.pack_into('>H', data, 28 + field, value)
    with pytest.raises(ValueError, match='region'):
        dgus_icl.catalog(data)


def test_normalizes_only_zero_padding_in_jpeg_scan_header():
    head = bytes.fromhex('ffd8 ffe00006 ffda0011')  # fake SOS bytes inside APP0
    scan_fields = bytes.fromhex('01 0100 003f00')
    scan_data = bytes.fromhex('11ff0022 ffd9')
    padded = head + bytes.fromhex('ffda000a') + scan_fields + b'\x00\x00' + scan_data
    expected = head + bytes.fromhex('ffda0008') + scan_fields + scan_data
    assert dgus_icl.normalize_jpeg(padded) == expected
    assert dgus_icl.normalize_jpeg(expected) == expected
    with pytest.raises(ValueError, match='padding'):
        dgus_icl.normalize_jpeg(padded[:len(head)+11] + b'\x01' + padded[len(head)+12:])
