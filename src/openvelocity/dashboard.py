"""Author Race DGUS display packages: show file, initialization file, icon library.

Byte layouts mirror the archived files this repository parses. Unknown fields are
copied from caller-provided templates rather than guessed. Encoders are validated
against the repository parsers; acceptance by the panel's own firmware is not
established by these encoders and no device write is performed here.
"""
from collections.abc import Mapping
import struct

from . import dgus_catalog

_SHOW_SIG = b'\x14DGUS_2\x10'
_ICL_SIG = b'DGUS_3'
_RECORD = 32
_FIRST_RECORD = 0x4000
_INIT_SIZE = 0x20000
_TEXT_TAIL = b'\x01\x00\x00\x00'  # observed on archived text records
_NUMERIC_TAIL = b'\x00\x03'  # observed on archived numeric records


def icon_record(vp: int, origin: tuple[int, int], value_bounds: tuple[int, int],
                icon_bounds: tuple[int, int], library: int) -> bytes:
    data = bytearray(struct.pack('>BBHHHHHHHHHB', 0x5a, 0x00, 0xffff, 10, vp,
                                 *origin, *value_bounds, *icon_bounds, library))
    return bytes(data) + b'\x00' * (_RECORD - len(data))


def text_record(vp: int, origin: tuple[int, int], color: int, box: tuple[int, int, int, int],
                text_length: int, font_ids: tuple[int, int] = (0, 0),
                font_dots: tuple[int, int] = (56, 56), tail: bytes = _TEXT_TAIL) -> bytes:
    if len(tail) != 4:
        raise ValueError('text tail must be 4 bytes')
    return (struct.pack('>BBHHHHHH4HH2B2B', 0x5a, 0x11, 0xffff, 13, vp,
                        *origin, color, *box, text_length, *font_ids, *font_dots)
            + tail)


def numeric_record(vp: int, origin: tuple[int, int], color: int, font_id: int,
                   font_x_dots: int, tail: bytes = _NUMERIC_TAIL) -> bytes:
    if len(tail) != 2:
        raise ValueError('numeric tail must be 2 bytes')
    return (struct.pack('>BBHHHHHHBB', 0x5a, 0x10, 0xffff, 13, vp,
                        *origin, color, font_id, font_x_dots)
            + tail + b'\x00' * (_RECORD - 16 - len(tail)))


def encode_show(template: bytes, pages: list[list[bytes]]) -> bytes:
    if len(template) < 16 or template[:8] != _SHOW_SIG:
        raise ValueError('template must start with the observed show signature')
    if not pages:
        raise ValueError('at least one page is required')
    count = len(pages)
    if not 0 < count <= (_FIRST_RECORD - 16) // 4 - 2:
        raise ValueError('too many pages for the directory')
    for page in pages:
        if not page or any(len(record) != _RECORD for record in page):
            raise ValueError('pages need non-empty 32-byte records')
    expected = _FIRST_RECORD + sum(len(page) for page in pages) * _RECORD
    erased = expected
    fill_count = (_FIRST_RECORD - 16 - 4 * count) // 4
    if fill_count < 0:
        raise ValueError('directory does not fit')
    data = bytearray(_FIRST_RECORD)
    data[:8] = _SHOW_SIG
    struct.pack_into('>H', data, 8, count - 1)   # the last page's number
    data[10:16] = template[10:16]
    entry = 16
    offset = _FIRST_RECORD
    for page in pages:
        struct.pack_into('>BBH', data, entry, len(page), 0, offset)
        entry += 4
        payload = b''.join(page)
        data[offset:offset + len(payload)] = payload
        offset += len(payload)
    for _ in range(fill_count):
        struct.pack_into('>BBH', data, entry, 0, 0, offset)
        entry += 4
    data[offset:offset + _RECORD] = b'\xff' * _RECORD
    return bytes(data)


def encode_init(defaults: dict[int, bytes]) -> bytes:
    data = bytearray(_INIT_SIZE)
    claimed = []
    for vp, raw in defaults.items():
        start = vp * 2
        if not (0x2000 <= start and start + len(raw) <= 0x20000):
            raise ValueError(f'vp {vp:#x} defaults fall outside the user window')
        claimed.append((start, start + len(raw), vp))
    for i, (a0, a1, vp_a) in enumerate(claimed):
        for b0, b1, vp_b in claimed[i + 1:]:
            if a0 < b1 and b0 < a1:
                raise ValueError(f'vp {vp_a:#x} and vp {vp_b:#x} defaults overlap')
    for vp, raw in defaults.items():
        start = vp * 2
        data[start:start + len(raw)] = raw
    return bytes(data)


def encode_icl(template: bytes, jpeg: bytes, width: int, height: int) -> bytes:
    if len(template) < 16 or template[:6] != _ICL_SIG:
        raise ValueError('template must start with the observed library signature')
    if not 0 < width <= 0xffff or not 0 < height <= 0xffff:
        raise ValueError('dimensions do not fit the record header')
    if len(jpeg) + 10 > 0xffff:
        raise ValueError('jpeg does not fit the observed 16-bit length fields')
    record_offset = _FIRST_RECORD
    size = record_offset + 10 + len(jpeg)
    data = bytearray(size)
    data[:6] = _ICL_SIG
    data[6:8] = template[6:8]
    data[12:13] = template[12:13]
    data[15:16] = template[15:16]
    struct.pack_into('>I', data, 8, size - 8)
    struct.pack_into('>H', data, 13, 0)  # one slot
    struct.pack_into('>I', data, 16, record_offset)
    struct.pack_into('>HHHI', data, record_offset, width, height, 0, len(jpeg))
    data[record_offset + 10:] = jpeg
    return bytes(data)


def crc16(data: bytes) -> int:
    """CRC-16 as Modbus has it. Libraries carry it over everything after their first 8 bytes (EV-350)."""
    crc = 0xffff
    for byte in data:
        crc = crc >> 8 ^ _CRC[(crc ^ byte) & 0xff]
    return crc


def _crc_entry(value: int) -> int:
    for _ in range(8):
        value = value >> 1 ^ 0xa001 if value & 1 else value >> 1
    return value


_CRC = [_crc_entry(i) for i in range(256)]


def library_record(offset: int, jpeg: bytes, width: int, height: int) -> bytes:
    """One picture as the observed libraries store it: the scan starts on a multiple of 4 and at least 8 zeros follow."""
    at = 2
    while jpeg[at + 1] != 0xda:
        if jpeg[at] != 0xff or jpeg[at + 1] in range(0xc1, 0xc4):
            raise ValueError('only baseline JPEG')
        at += 2 + int.from_bytes(jpeg[at + 2:at + 4], 'big')
    length = int.from_bytes(jpeg[at + 2:at + 4], 'big')
    scan = at + 2 + length
    spare = -(offset + 10 + scan) % 4
    head = jpeg[:at + 2] + (length + spare).to_bytes(2, 'big') + jpeg[at + 4:scan] + bytes(spare)
    tail = jpeg[scan:jpeg.rindex(b'\xff\xd9') + 2] + bytes(8)
    tail += bytes(-(offset + 10 + len(head) + len(tail)) % 4)
    return struct.pack('>HHHI', width, height, len(head), len(tail)) + head + tail


def encode_library(pictures: Mapping[int, tuple[bytes, int, int]]) -> bytes:
    """A library from baseline JPEGs: {number: (jpeg, width, height)}. Gives back the observed ones byte for byte."""
    last = max(pictures)
    table, records, at = [0] * (last + 1), [], 16 + 4 * (last + 1)
    for number in sorted(pictures):
        record = library_record(at, *pictures[number])
        table[number] = at
        records.append(record)
        at += len(record)
    body = struct.pack('>IBHB', at - 8, 4, last, 0) + struct.pack(f'>{last + 1}I', *table) + b''.join(records)
    return _ICL_SIG + struct.pack('<H', crc16(body)) + body


def new_show(show: bytes, pages: dict[int, list[bytes]]) -> bytes:
    """The owner's page file with these pages replaced and every other page as it was."""
    parsed = dgus_catalog.parse_show(show)["pages"]
    old = [[show[c["offset"]:c["offset"] + 32] for c in p["controls"]] for p in parsed]
    if encode_show(show, old) != show:
        raise ValueError("this page file isn't laid out like the ones we know")
    return encode_show(show, [pages.get(i, records) for i, records in enumerate(old)])


def in_use(show: bytes, start: bytes, variable: int) -> bool:
    """Whether a page shows this variable, or the start-up file gives it a value."""
    used = {c["vp"] for p in dgus_catalog.parse_show(show)["pages"] for c in p["controls"]}
    return variable in used or any(start[2 * variable:2 * variable + 2])
