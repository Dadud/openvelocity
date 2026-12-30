#!/usr/bin/env python3
"""Inventory tool: verify archive manifest hashes and emit machine-readable inventory.

Usage:
  python tools/inventory/run_inventory.py [--archive PATH] [--json OUT.json]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from openvelocity import config, inventory  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", default=None)
    ap.add_argument("--json", default=None, help="write inventory JSON here")
    args = ap.parse_args()

    archive = config.resolve_archive(args.archive)
    problem = config.archive_error(archive)
    if problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2

    report = inventory.verify_archive(archive)
    inv = inventory.build_inventory(archive)
    payload = {"verification": report, "inventory": inv}
    text = json.dumps(payload, indent=2)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text, encoding="utf-8")
        print(f"wrote {args.json}")
    print(
        f"verified={len(report['verified'])} mismatch={len(report['mismatch'])} "
        f"missing={len(report['missing'])} components={len(inv['components'])}"
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
