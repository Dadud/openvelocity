"""Offline catalog for the observed Race DGUS_2 show and initialization files."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

_SIGNATURE = b'\x14DGUS_2\x10'
_RECORD_SIZE = 32
_DIRECTORY_OFFSET = 16
_FIRST_RECORD = 0x4000
_TYPE_NAMES = {0x00: 'variable icon', 0x10: 'numeric data', 0x11: 'text'}


def parse_show(data: bytes) -> dict:
    """Read the archive's observed compact directory and DGUS II control headers.

    Sequential groups are candidate pages, not verified screen identities. Bytes
    outside the record span and type-specific descriptions are not interpreted.
    """
    if len(data) < _FIRST_RECORD or not data.startswith(_SIGNATURE):
        raise ValueError('not an observed Race DGUS_2 show-file layout')
    count = struct.unpack_from('>H', data, 8)[0]
    if not 0 < count <= (_FIRST_RECORD - _DIRECTORY_OFFSET) // 4:
        raise ValueError('invalid group count')
    pages, totals = [], Counter()
    expected = _FIRST_RECORD
    for i in range(count):
        length, reserved, start = struct.unpack_from('>BBH', data, _DIRECTORY_OFFSET + 4*i)
        end = start + length * _RECORD_SIZE
        if reserved or start != expected or end > len(data):
            raise ValueError(f'bad record span in group {i}')
        controls = []
        for offset in range(start, end, _RECORD_SIZE):
            marker, kind, sp, words, vp = struct.unpack_from('>BBHHH', data, offset)
            if marker != 0x5a:
                raise ValueError(f'missing control marker at {offset:#x}')
            totals[kind] += 1
            controls.append({'offset': offset, 'type': kind, 'sp': sp, 'description_words': words, 'vp': vp})
        pages.append({'index': i, 'offset': start, 'controls': controls})
        expected = end
    return {'group_count': count, 'control_count': sum(totals.values()), 'pages': pages,
            'type_counts': {f'0x{k:02x}': v for k, v in sorted(totals.items())},
            'known_type_names': {f'0x{k:02x}': v for k, v in _TYPE_NAMES.items()},
            'trailing_bytes': len(data) - expected}


def parse_initialization(data: bytes) -> dict:
    """List nonzero BE words in the documented user variable region of file 22."""
    if len(data) not in (0x20000, 0x20004):
        raise ValueError('unexpected Race initialization file size')
    values = struct.iter_unpack('>H', data[0x2000:0x20000])
    return {'nonzero_words': [{'vp': vp, 'value': val} for vp, (val,) in enumerate(values, 0x1000) if val],
            'trailing_bytes': len(data) - 0x20000}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('show', type=Path)
    parser.add_argument('initialization', type=Path)
    args = parser.parse_args()
    try:
        a, b = args.show.read_bytes(), args.initialization.read_bytes()
        print(json.dumps({'show_sha256': hashlib.sha256(a).hexdigest(), 'init_sha256': hashlib.sha256(b).hexdigest(),
                          'show': parse_show(a), 'initialization': parse_initialization(b)}, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
