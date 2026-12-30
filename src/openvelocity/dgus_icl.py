"""Catalog record boundaries in the observed Tuner-bundled DGUS_3 libraries."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct


def catalog(data: bytes) -> dict:
    if len(data) < 16 or not data.startswith(b'DGUS_3'):
        raise ValueError('not an observed DGUS_3 library')
    if struct.unpack_from('>I', data, 8)[0] != len(data) - 8:
        raise ValueError('inconsistent library length')
    slots = struct.unpack_from('>H', data, 13)[0] + 1
    table_end = 16 + slots * 4
    if table_end > len(data):
        raise ValueError('truncated slot table')
    populated = [(i, addr) for i, (addr,) in enumerate(struct.iter_unpack('>I', data[16:table_end])) if addr]
    offsets = [addr for _, addr in populated] + [len(data)]
    if not populated or offsets[0] < table_end or any(a >= b for a, b in zip(offsets, offsets[1:])):
        raise ValueError('invalid or unordered record offsets')
    entries = []
    for (item_id, start), end in zip(populated, offsets[1:]):
        jpeg = start + 10
        if end - jpeg < 5 or data[jpeg:jpeg+3] != b'\xff\xd8\xff' or data.rfind(b'\xff\xd9', jpeg+3, end) < 0:
            raise ValueError(f'missing bounded JPEG markers in slot {item_id}')
        width, height, u16, u32 = struct.unpack_from('>HHHI', data, start)
        if not width or not height:
            raise ValueError(f'invalid image dimensions in slot {item_id}')
        entries.append({'id': item_id, 'offset': start, 'end_offset': end,
                        'width': width, 'height': height, 'raw_u16': u16,
                        'raw_u32': u32, 'jpeg_offset': jpeg})
    return {'slot_count': slots, 'entries': entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path)
    args = parser.parse_args()
    try:
        data = args.library.read_bytes()
        print(json.dumps({'sha256': sha256(data).hexdigest(), 'size': len(data), **catalog(data)}, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
