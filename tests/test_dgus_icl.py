import struct

import pytest

from openvelocity import dgus_icl


def sample():
    data = bytearray(44)
    data[:6] = b'DGUS_3'
    struct.pack_into('>I', data, 8, len(data) - 8)
    struct.pack_into('>H', data, 13, 2)
    struct.pack_into('>III', data, 16, 28, 0, 0)
    struct.pack_into('>HHHI', data, 28, 120, 36, 10, 4)
    data[38:44] = bytes.fromhex('ffd8ff00ffd9')
    return data


def test_reads_sparse_slots_and_bounded_image_metadata():
    out = dgus_icl.catalog(sample())
    assert out['slot_count'] == 3
    assert out['entries'] == [{'id': 0, 'offset': 28, 'end_offset': 44, 'width': 120,
                               'height': 36, 'raw_u16': 10, 'raw_u32': 4, 'jpeg_offset': 38}]


@pytest.mark.parametrize('offset,value', [(11, 0), (19, 24), (23, 28), (40, 0)])
def test_rejects_bad_length_bad_table_alias_and_missing_marker(offset, value):
    data = sample()
    data[offset] = value
    with pytest.raises(ValueError):
        dgus_icl.catalog(data)
