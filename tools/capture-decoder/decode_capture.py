#!/usr/bin/env python3
"""Capture decoder tool: parse a JSONL capture container.

Usage:
  python tools/capture-decoder/decode_capture.py CAPTURE.jsonl [--json OUT.json]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from openvelocity import capture  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    frames, errors = capture.parse_jsonl(Path(args.file).read_text(encoding="utf-8"))
    payload = {
        "summary": capture.summarize(frames),
        "parse_errors": [{"line": e.line, "problem": e.problem} for e in errors],
        "frames": [
            {
                "index": f.index,
                "dir": f.direction,
                "len": len(f.data),
                "data_hex": f.data.hex(),
                "report_id_guess": f.report_id_guess(),
                "note": f.note,
            }
            for f in frames
        ],
    }
    text = json.dumps(payload, indent=2)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text, encoding="utf-8")
        print(f"wrote {args.json}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
