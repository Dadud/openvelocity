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
        if u16 + u32 != end - jpeg:
            raise ValueError(f'record region disagrees with header length in slot {item_id}')
        eoi = data.rfind(b'\xff\xd9', jpeg, end)
        entries.append({'id': item_id, 'offset': start, 'end_offset': end,
                        'width': width, 'height': height, 'raw_u16': u16,
                        'raw_u32': u32, 'jpeg_offset': jpeg,
                        'trailing_zero_bytes': end - (eoi + 2)})
    return {'slot_count': slots, 'entries': entries}


def normalize_jpeg(data: bytes) -> bytes:
    """Remove only the observed zero padding inside the first scan header."""
    if not data.startswith(b'\xff\xd8'):
        raise ValueError('missing JPEG start')
    pos = 2
    while pos + 4 <= len(data) and data[pos] == 0xff:
        marker = data[pos+1]
        length = int.from_bytes(data[pos+2:pos+4], 'big')
        end = pos + 2 + length
        if length < 2 or end > len(data):
            raise ValueError('invalid JPEG segment length')
        if marker == 0xda:
            components = data[pos+4] if length >= 3 else 0
            expected = 6 + 2 * components
            if not 1 <= components <= 4 or not expected <= length <= expected + 3:
                raise ValueError('unsupported JPEG scan header')
            if any(data[pos+2+expected:end]):
                raise ValueError('nonzero JPEG scan header padding')
            eoi = data.rfind(b'\xff\xd9', end)
            if eoi < 0:
                raise ValueError('missing JPEG end')
            return (data[:pos+2] + expected.to_bytes(2, 'big')
                    + data[pos+4:pos+2+expected] + data[end:eoi+2])
        pos = end
    raise ValueError('missing JPEG scan')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path)
    parser.add_argument('--extract-jpeg', type=Path, help='write viewing copies into a new local directory')
    args = parser.parse_args()
    try:
        data = args.library.read_bytes()
        report = catalog(data)
        if args.extract_jpeg is not None:
            images = [(row['id'], normalize_jpeg(data[row['jpeg_offset']:row['end_offset']]))
                      for row in report['entries']]
            args.extract_jpeg.mkdir(parents=True, exist_ok=False)
            for slot, image in images:
                (args.extract_jpeg / f'{slot:04d}.jpg').write_bytes(image)
        print(json.dumps({'sha256': sha256(data).hexdigest(), 'size': len(data), **report}, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
