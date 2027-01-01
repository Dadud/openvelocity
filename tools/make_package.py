#!/usr/bin/env python3
"""Put our programs and our screen design into one file. Offline: no device writes.

    python openfw/build.py generated/openfw
    python tools/make_package.py generated/openfw OUT.ovfw

Needs Pillow and the free font Inter for the screen part. Nothing of the maker's goes in.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools" / "dashboard")]

import build_skin  # noqa: E402
from openvelocity import dashboard, package  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("build", type=Path, help="the folder openfw/build.py wrote")
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    pictures, pages = build_skin.design()
    data = package.make({
        "main.bin": (args.build / "main.bin").read_bytes(),
        "panel.bin": (args.build / "panel.bin").read_bytes(),
        "screen-pictures.icl": dashboard.encode_library({n: (build_skin.jpeg(i), *i.size) for n, i in pictures.items()}),
        "screen-pages.json": json.dumps({"always": build_skin.ALWAYS, "pages": {str(n): [r.hex() for r in pages[n]] for n in sorted(pages)}},
                                        indent=0).encode(),
    })
    package.read(data)
    args.out.write_bytes(data)
    print(f"{args.out.name}: {len(data):,} bytes, SHA-256 {package.hashlib.sha256(data).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
