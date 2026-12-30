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
_TYPE_NAMES = {0x00: 'variable icon', 0x02: 'slider', 0x04: 'image animation',
               0x05: 'icon rotation', 0x10: 'numeric data', 0x11: 'text'}


def _control_details(data: bytes, offset: int, kind: int) -> dict:
    # T5L DGUSII guide sections 7.2, 7.4, 7.6, 7.7, 7.12 and 7.13.
    # Preserve endpoint order; a descending axis is valid.
    if kind not in _TYPE_NAMES:
        return {}
    if kind == 0x02:
        v0, v1, q0, q1, icon, secondary = struct.unpack_from('>6H', data, offset + 8)
        mode = data[offset + 0x15]
        return {'input_value_endpoints_raw': [v0, v1], 'travel_endpoints_raw': [q0, q1],
                'icon_id': icon, 'secondary_position': secondary,
                'axis': {0: 'horizontal', 1: 'vertical'}.get(mode, 'unknown'),
                'mode_raw': mode, 'icon_library': data[offset + 0x16]}
    if kind == 0x04:
        begin, end, ticks, library, end_pic = struct.unpack_from('>HHBBH', data, offset + 8)
        return {'picture_bounds': [begin, end], 'frame_ms': ticks * 8,
                'picture_library': library, 'end_picture_raw': end_pic}
    if kind == 0x05:
        icon, ix, iy, px, py, v0, v1, a0, a1, mode, lib = struct.unpack_from('>9HBB', data, offset + 8)
        return {'icon_id': icon, 'icon_center': [ix, iy], 'page_center': [px, py],
                'input_value_endpoints_raw': [v0, v1], 'angle_endpoints_half_degrees': [a0, a1],
                'vp_mode_raw': mode, 'icon_library': lib}
    x, y = struct.unpack_from('>HH', data, offset + 8)
    detail = {'origin': [x, y]}
    if kind == 0x00:
        v0, v1, i0, i1, lib = struct.unpack_from('>HHHHB', data, offset + 12)
        detail.update(value_bounds_raw=[v0, v1], icon_bounds=[i0, i1], icon_library=lib)
    else:
        detail['color_rgb565'] = struct.unpack_from('>H', data, offset + 12)[0]
        if kind == 0x10:
            detail.update(font_id=data[offset + 14], font_x_dots=data[offset + 15])
        else:
            detail.update(box=list(struct.unpack_from('>4H', data, offset + 14)),
                          text_length_bytes=struct.unpack_from('>H', data, offset + 22)[0],
                          font_ids=list(data[offset + 24:offset + 26]),
                          font_dots=list(data[offset + 26:offset + 28]))
    return detail


def parse_show(data: bytes, *, include_details: bool = False) -> dict:
    """Read the archive's observed compact directory and DGUS II control headers.

    Sequential groups are candidate pages, not verified screen identities. Bytes
    outside the record span are not interpreted. Known control fields are optional.
    """
    if len(data) < _FIRST_RECORD or not data.startswith(_SIGNATURE):
        raise ValueError('not an observed Race DGUS_2 show-file layout')
    count = struct.unpack_from('>H', data, 8)[0]
    if not 0 < count <= (_FIRST_RECORD - _DIRECTORY_OFFSET) // 4:
        raise ValueError('invalid group count')
    pages, totals = [], Counter()
    expected = _FIRST_RECORD
    for i in range(count + 1):
        entry = _DIRECTORY_OFFSET + 4*i
        if entry + 4 > _FIRST_RECORD:
            break
        length, reserved, start = struct.unpack_from('>BBH', data, entry)
        end = start + length * _RECORD_SIZE
        # Both archived files have an extra populated entry at index `count`,
        # then an empty entry pointing at exactly one erased record at EOF.
        if i == count:
            if (not length or reserved or start != expected or entry + 8 > _FIRST_RECORD
                    or end + _RECORD_SIZE != len(data)
                    or struct.unpack_from('>BBH', data, entry + 4) != (0, 0, end)
                    or data[end:] != b'\xff' * _RECORD_SIZE):
                break
        if reserved or start != expected or end > len(data):
            raise ValueError(f'bad record span in group {i}')
        controls = []
        for offset in range(start, end, _RECORD_SIZE):
            marker, kind, sp, words, vp = struct.unpack_from('>BBHHH', data, offset)
            if marker != 0x5a:
                raise ValueError(f'missing control marker at {offset:#x}')
            totals[kind] += 1
            control = {'offset': offset, 'type': kind, 'sp': sp, 'description_words': words, 'vp': vp}
            if include_details and (details := _control_details(data, offset, kind)):
                control['details'] = details
            controls.append(control)
        pages.append({'index': i, 'offset': start, 'controls': controls})
        expected = end
    fill = None
    fill_offset = _DIRECTORY_OFFSET + len(pages) * 4
    fill_count = (_FIRST_RECORD - fill_offset) // 4
    if (fill_count and expected <= 0xffff and data[expected:] == b'\xff' * _RECORD_SIZE
            and data[fill_offset:_FIRST_RECORD] == struct.pack('>BBH', 0, 0, expected) * fill_count):
        fill = {'offset': fill_offset, 'entry_count': fill_count, 'target_offset': expected}
    return {'group_count': len(pages), 'directory_header_word': count,
            'terminal_directory_fill': fill,
            'control_count': sum(totals.values()), 'pages': pages,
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


def text_defaults(show: dict, data: bytes) -> list[dict]:
    """Join text controls to file-22 bytes, not live strings or field labels."""
    references: dict[tuple[int, int], list[int]] = {}
    for page in show['pages']:
        for control in page['controls']:
            if control['type'] == 0x11 and 'details' in control:
                key = (control['vp'], control['details']['text_length_bytes'])
                references.setdefault(key, []).append(control['offset'])
    rows = []
    for (vp, length), offsets in sorted(references.items()):
        start, end = vp * 2, vp * 2 + length
        raw = data[start:end] if length and 0x2000 <= start < end <= min(0x20000, len(data)) else None
        leading = raw.split(b'\x00', 1)[0] if raw is not None else b''
        preview = leading.decode('ascii') if leading and all(32 <= byte < 127 for byte in leading) else None
        rows.append({'vp': vp, 'length_bytes': length, 'initial_hex': None if raw is None else raw.hex(),
                     'ascii_preview': preview, 'control_offsets': offsets})
    return rows


def sp_initializers(show: dict, data: bytes) -> list[dict]:
    """Classify archived initialization bytes behind non-sentinel SPs, not runtime memory."""
    refs: dict[tuple[int, int], list[int]] = {}
    for page in show['pages']:
        for control in page['controls']:
            if control['sp'] != 0xffff:
                key = (control['sp'], control['description_words'])
                refs.setdefault(key, []).append(control['offset'])
    rows = []
    for (sp, words), offsets in sorted(refs.items()):
        start, end = 2 * sp, 2 * (sp + words)
        state = 'out-of-window'
        if 0x2000 <= start < end <= min(0x20000, len(data)):
            state = 'nonzero' if any(data[start:end]) else 'zero'
        rows.append({'sp': sp, 'description_words': words, 'state': state, 'control_offsets': offsets})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('show', type=Path)
    parser.add_argument('initialization', type=Path)
    parser.add_argument('--details', action='store_true', help='decode known icon, numeric and text fields')
    args = parser.parse_args()
    try:
        a, b = args.show.read_bytes(), args.initialization.read_bytes()
        show = parse_show(a, include_details=args.details)
        initialization = parse_initialization(b)
        if args.details:
            initialization['text_defaults'] = text_defaults(show, b)
            initialization['sp_initializers'] = sp_initializers(show, b)
        print(json.dumps({'show_sha256': hashlib.sha256(a).hexdigest(), 'init_sha256': hashlib.sha256(b).hexdigest(),
                          'show': show, 'initialization': initialization}, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
