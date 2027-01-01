"""Decode Xwchc v2.2 memory operations for explicitly selected QingKe code.

Several encodings overlap standard extensions. Do not autodetect a CPU or code
ranges with this decoder; call it only at known instruction boundaries.
Encoding reference: https://sourceware.org/pipermail/binutils/2026-December/153501.html
"""
from __future__ import annotations

_REGULAR = {0x2000: 'lbu', 0x2002: 'lhu', 0xa000: 'sb', 0xa002: 'sh'}
_STACK = {0x8000: 'lbu', 0x8020: 'lhu', 0x8040: 'sb', 0x8060: 'sh'}


def decode(word: int) -> tuple[str, int, int, int] | None:
    """Return (operation, data register, base register, byte offset) if matched."""
    if not 0 <= word <= 0xffff:
        return None
    reg = 8 + ((word >> 2) & 7)
    if op := _REGULAR.get(word & 0xe003):
        base = 8 + ((word >> 7) & 7)
        imm = ((word >> 5) & 3) << 1
        if word & 2:
            imm |= ((word >> 10) & 7) << 3
        else:
            imm |= (((word >> 10) & 3) << 3) | ((word >> 12) & 1)
        return op, reg, base, imm
    if op := _STACK.get(word & 0xf863):
        imm = (word >> 7) & 15
        if word & 0x20:
            imm = (((word >> 8) & 7) << 1) | (((word >> 7) & 1) << 4)
        return op, reg, 2, imm
    return None
