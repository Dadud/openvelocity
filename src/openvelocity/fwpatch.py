"""Apply a declared patch to a private copy of the stock base firmware. Offline only.

A patch is a JSON file holding our own bytes, the addresses they go to, and hashes of the
stock bytes they replace, so no vendor code is stored in the repository. Applying one is
strict: the input must be the exact stock file the patch was written for, only the main
chip (part 4) and the panel (part 3) can be changed, and the result is compared with the
input byte by byte. The motor controller (part 2) and the radio (part 1) are never touched.

Nothing here talks to a wheel.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys

VECTOR_TABLE = 0x150  # start of each program: stack pointer, reset address, interrupt vectors


@dataclass(frozen=True)
class Region:
    start: int  # offset in the base file
    end: int | None
    base: int  # address the chip runs it from
    what: str


PATCHABLE = {
    3: Region(0x39000, 0x42000, 0x08010000, "control panel"),
    4: Region(0x48000, None, 0x08010000, "main chip"),
}
PROTECTED = {
    1: Region(0x00000, 0x2C000, 0, "radio"),
    2: Region(0x2C000, 0x39000, 0x08006000, "motor controller"),
}


class PatchError(ValueError):
    """The patch or the input file is not acceptable. Nothing was produced."""


@dataclass(frozen=True)
class Edit:
    address: int
    new: bytes
    was: str  # "blank" (all 0xff) or the SHA-256 of the stock bytes
    why: str


@dataclass(frozen=True)
class Patch:
    name: str
    title: str
    stock_sha256: str
    part: int
    edits: tuple[Edit, ...]


@dataclass(frozen=True)
class Change:
    start: int  # offset in the base file
    length: int
    changed: int
    why: str


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_patch(path: str | Path) -> Patch:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        edits = tuple(Edit(int(e["at"], 16), bytes.fromhex(e["new"]), e["was"], e["why"])
                      for e in raw["edits"])
        return Patch(raw["name"], raw["title"], raw["stock_sha256"], raw["part"], edits)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise PatchError(f"cannot read patch {path}: {exc}") from exc


def part_bytes(data: bytes, part: int) -> bytes:
    region = {**PATCHABLE, **PROTECTED}[part]
    return data[region.start:region.end]


def apply_patch(stock: bytes, patch: Patch) -> tuple[bytes, list[Change]]:
    """Return the patched file and what changed. Raises PatchError without a result."""
    if patch.part not in PATCHABLE:
        what = PROTECTED[patch.part].what if patch.part in PROTECTED else "unknown"
        raise PatchError(f"part {patch.part} ({what}) must not be patched")
    if sha256(stock) != patch.stock_sha256:
        raise PatchError("input is not the stock file this patch was made for")
    if not patch.edits:
        raise PatchError("patch has no edits")
    region = PATCHABLE[patch.part]
    region_end = region.end if region.end is not None else len(stock)
    out = bytearray(stock)
    spans: list[tuple[int, int, str]] = []
    for edit in sorted(patch.edits, key=lambda e: e.address):
        start = region.start + edit.address - region.base
        end = start + len(edit.new)
        if not edit.new:
            raise PatchError(f"empty edit at {edit.address:#x}")
        if start < region.start + VECTOR_TABLE or end > region_end:
            raise PatchError(f"edit at {edit.address:#x} is outside the {region.what}'s code")
        if spans and start < spans[-1][1]:
            raise PatchError(f"edit at {edit.address:#x} overlaps the one before it")
        old = stock[start:end]
        if edit.was == "blank":
            if old.strip(b"\xff"):
                raise PatchError(f"space at {edit.address:#x} is not blank")
        elif sha256(old) != edit.was:
            raise PatchError(f"stock bytes at {edit.address:#x} are not what the patch expects")
        out[start:end] = edit.new
        spans.append((start, end, edit.why))
    patched = bytes(out)
    return patched, verify(stock, patched, spans)


def verify(stock: bytes, patched: bytes, spans: list[tuple[int, int, str]]) -> list[Change]:
    """Independently compare the files; every difference must lie inside a declared edit."""
    if len(stock) != len(patched):
        raise PatchError("patched file has a different length")
    for part in PROTECTED:
        if part_bytes(stock, part) != part_bytes(patched, part):
            raise PatchError(f"the {PROTECTED[part].what} would change")
    differs = [i for i, (a, b) in enumerate(zip(stock, patched)) if a != b]
    changes = [Change(s, e - s, sum(s <= i < e for i in differs), why) for s, e, why in spans]
    if sum(c.changed for c in changes) != len(differs):
        raise PatchError("bytes changed outside the declared edits")
    if not differs:
        raise PatchError("the patch changes nothing")
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m openvelocity.fwpatch",
        description="Patch a private copy of the stock base firmware. Never contacts a wheel.")
    parser.add_argument("patch", help="patch JSON, for example tools/firmware-patch/select-latch.json")
    parser.add_argument("stock", help="your own copy of the stock base firmware")
    parser.add_argument("-o", "--out", help="write the patched file here (keep it under generated/)")
    args = parser.parse_args(argv)
    try:
        patch = load_patch(args.patch)
        stock = Path(args.stock).read_bytes()
        patched, changes = apply_patch(stock, patch)
        if args.out:
            out = Path(args.out)
            if out.exists():
                raise PatchError(f"{out} already exists")
            out.write_bytes(patched)
    except (OSError, PatchError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(f"{patch.name}: {patch.title}")
    for change in changes:
        print(f"  file {change.start:#x}, {change.length} bytes ({change.changed} differ): {change.why}")
    print(f"  everything else is identical; {len(patched)} bytes, sha256 {sha256(patched)}")
    print("  untested on hardware; nothing was sent to a wheel")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
