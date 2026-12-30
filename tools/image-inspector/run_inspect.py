#!/usr/bin/env python3
"""Image inspector tool: run the offline inspector over image files.

Usage:
  python tools/image-inspector/run_inspect.py FILE [FILE...] [--json OUT.json]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from openvelocity import image_inspector  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    reports = [image_inspector.inspect_file(f) for f in args.files]
    text = json.dumps(reports, indent=2)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text, encoding="utf-8")
        print(f"wrote {args.json}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
