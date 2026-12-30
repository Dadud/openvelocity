"""Offline firmware-image inspection: hashes, entropy, strings, architecture signals.

Decoders are pure functions over bytes (no I/O) so they are directly unit-testable.
Every architectural conclusion is reported as raw values + a labeled hypothesis;
nothing here asserts exact hardware. See docs/evidence.tsv for observations.
"""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

_MAX_STRINGS = 4000


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def entropy(data: bytes) -> float:
    """Shannon entropy in bits/byte over the whole buffer."""
    if not data:
        return 0.0
    freq = [0] * 256
    for chunk in iter(lambda: data, b""):  # single pass guard for huge buffers
        break
    counts = _byte_counts(data)
    total = len(data)
    ent = 0.0
    for c in counts:
        if c:
            p = c / total
            ent -= p * math.log2(p)
    return ent


def _byte_counts(data: bytes) -> list[int]:
    freq = [0] * 256
    view = memoryview(data)
    step = 1 << 20
    for off in range(0, len(view), step):
        chunk = view[off : off + step]
        for b in chunk.tobytes():
            freq[b] += 1
    return freq


def _entropy_window(data: bytes, size: int) -> float:
    return entropy(data[:size]) if len(data) > size else entropy(data)


def summarize(path: str | Path, header_len: int = 64) -> dict:
    """Full summary of one file: hashes, size, header bytes, entropy profile."""
    data = Path(path).read_bytes()
    return {
        "file": Path(path).name,
        "size": len(data),
        "md5": md5(data),
        "sha256": sha256(data),
        "header_hex": data[:header_len].hex(" "),
        "entropy_total": round(entropy(data), 4),
        "entropy_head4k": round(_entropy_window(data, 4096), 4),
        "entropy_tail4k": round(entropy(data[-4096:]), 4) if len(data) > 4096 else None,
    }


_ASCII = re.compile(rb"[\x20-\x7e]{%d,}")
_UTF16 = re.compile(rb"(?:[\x20-\x7e]\x00){%d,}")


def extract_strings(data: bytes, min_len: int = 6, limit: int = _MAX_STRINGS) -> list[dict]:
    """ASCII and UTF-16LE string candidates with file offsets (evidence-friendly)."""
    out: list[dict] = []
    for m in re.finditer(rb"[\x20-\x7e]{%d,}" % min_len, data):
        out.append({"offset": m.start(), "enc": "ascii", "text": m.group().decode("ascii")})
        if len(out) >= limit:
            return out
    for m in re.finditer(rb"(?:[\x20-\x7e]\x00){%d,}" % min_len, data):
        out.append({"offset": m.start(), "enc": "utf16le", "text": m.group().decode("utf-16le")})
        if len(out) >= limit:
            break
    return out


def arm_vector_candidate(data: bytes) -> dict | None:
    """Classic Cortex-M image signal: word0 = initial SP in SRAM, word1 = reset
    handler (thumb bit set) in flash. Reports raw values; load base is a
    hypothesis (vector table assumed at file offset 0)."""
    if len(data) < 8:
        return None
    sp = int.from_bytes(data[0:4], "little")
    rst = int.from_bytes(data[4:8], "little")
    sp_ok = 0x20000000 <= sp < 0x20100000
    thumb = bool(rst & 1)
    reset = rst & ~1
    flash_ok = 0x08000000 <= reset < 0x08200000
    if not (sp_ok and thumb and flash_ok):
        return None
    return {
        "kind": "arm_cortexm_vector_table",
        "initial_sp": f"0x{sp:08X}",
        "reset_handler": f"0x{rst:08X}",
        "reset_addr": f"0x{reset:08X}",
        "load_base_hypothesis": f"0x{reset & ~0xFFF:08X}",
        "confidence": "observed (values); base=sector-aligned inference",
    }


def riscv_jal_imm(word: int) -> int | None:
    """Decode a RISC-V J-type JAL immediate. Returns None if not JAL."""
    if (word & 0x7F) != 0x6F:
        return None
    imm = (
        ((word >> 31) & 0x1) << 20
        | ((word >> 12) & 0xFF) << 12
        | ((word >> 20) & 0x1) << 11
        | ((word >> 21) & 0x3FF) << 1
    )
    if imm >= 1 << 20:
        imm -= 1 << 21
    return imm


def riscv_trampoline(data: bytes) -> dict | None:
    """WCH-family images observed starting with a JAL word. Target offset is
    PC-relative from the image start; the absolute flash base differs per chip
    family (CH58x maps code at 0x0, CH32V20x at 0x08000000) and is NOT assumed."""
    if len(data) < 4:
        return None
    word = int.from_bytes(data[0:4], "little")
    imm = riscv_jal_imm(word)
    if imm is None:
        return None
    return {
        "kind": "riscv_jal_trampoline",
        "word": f"0x{word:08X}",
        "target_offset": imm,
        "target_offset_hex": f"0x{imm & 0xFFFFF:X}",
        "confidence": "observed (decode); absolute base unknown per family",
    }


def compare_images(a: bytes, b: bytes) -> dict:
    """Byte-level comparison of two raw images."""
    ndiff = sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
    if first is None and len(a) != len(b):
        first = min(len(a), len(b))
    return {
        "size_a": len(a),
        "size_b": len(b),
        "equal": a == b,
        "first_diff_offset": first,
        "differing_bytes": ndiff,
        "similarity_pct": round(100.0 * (1 - ndiff / max(len(a), len(b), 1)), 3),
    }


_DGUS_SIG = b"\x14DGUS_2"


def dgus_scan(data: bytes) -> dict:
    """DWIN DGUS-II show-file probe: signature + tolerant record walk.

    The record grammar is NOT vendor-documented here; the walker treats byte0 as
    a record length and reports what a consistent walk would yield. All outputs
    are hypotheses for later confirmation against DWIN tooling."""
    result: dict = {
        "signature": _DGUS_SIG.decode("latin-1"),
        "signature_ok": data.startswith(_DGUS_SIG),
        "confidence": "signature observed; record walk inferred",
    }
    if not result["signature_ok"]:
        return result
    pos, records, lens, anomalies = 8, [], [], 0
    vps: list[int] = []
    while pos < len(data) and len(records) < 10000:
        n = data[pos]
        if n < 4 or pos + n > len(data):
            anomalies += 1
            break
        rec = data[pos : pos + n]
        records.append(pos)
        lens.append(n)
        if len(vps) < 64:
            vps.append(int.from_bytes(rec[2:4], "little"))  # VP guess, unverified
        pos += n
    result.update(
        {
            "records_walked": len(records),
            "walk_end": pos,
            "walk_complete": pos >= len(data),
            "anomalies": anomalies,
            "length_histogram": {str(l): lens.count(l) for l in sorted(set(lens))[:12]},
            "vp_guesses_first16": [f"0x{v:04X}" for v in vps[:16]],
        }
    )
    return result


def inspect_file(path: str | Path) -> dict:
    """One-file report combining summary + architecture signal candidates + DGUS probe."""
    data = Path(path).read_bytes()
    report = summarize(path)
    report["arm_vector_candidate"] = arm_vector_candidate(data)
    report["riscv_trampoline"] = riscv_trampoline(data)
    if data.startswith(_DGUS_SIG):
        report["dgus"] = dgus_scan(data)
    interesting = [
        s
        for s in extract_strings(data, 8, 800)
        if re.search(r"(?i)(version|v\d+\.\d+|lib|build|20[12]\d|firmware|ui)", s["text"])
    ]
    report["strings_notable"] = interesting[:40]
    return report
