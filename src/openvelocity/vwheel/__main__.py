"""Run our two programs on the virtual wheel.

    python openfw/build.py generated/openfw
    python -m openvelocity.vwheel generated/openfw [SCENARIO ...] [--seed N] [--out REPORT.json]

Exit code 1 if anything fails or needs hardware that isn't modelled. No device access.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .scenarios import SCENARIOS, Lab
from .verdict import FAIL, UNSUPPORTED, Result, judge, report, save
from .world import Unmodelled


def one(job: tuple[str, Lab]) -> Result:
    name, lab = job
    try:
        return SCENARIOS[name](lab)
    except Unmodelled as problem:
        result = judge(name, "logic", False, "Stopped at hardware nobody has modelled.")
        result.status, result.problems = UNSUPPORTED, [str(problem)]
        return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="openvelocity.vwheel", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="holds panel.bin and main.bin")
    parser.add_argument("scenario", nargs="*", help=f"any of: {', '.join(SCENARIOS)}. Default: all")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=None)
    parser.add_argument("--stock", type=Path, help="your own copy of the stock base file, for the runs that need it")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    unknown = set(args.scenario) - set(SCENARIOS)
    if unknown:
        parser.error(f"unknown scenario: {', '.join(sorted(unknown))}")
    images = {}
    for name in ("panel", "main"):
        path = args.folder / f"{name}.bin"
        if not path.is_file():
            parser.error(f"{path} is missing; build it with openfw/build.py")
        images[name] = path.read_bytes()
    lab = Lab(images["panel"], images["main"], args.seed, stock=args.stock.read_bytes() if args.stock else None)
    results = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for r in pool.map(one, [(name, lab) for name in args.scenario or SCENARIOS]):
            results.append(r)
            print(f"{r.status:<13} {r.name} ({r.claim})\n              {r.text}")
            if r.measured:
                print("              " + ", ".join(f"{k}: {v}" for k, v in r.measured.items()))
            for problem in r.problems:
                print(f"              problem: {problem}", flush=True)
    print("\nSimulation only. This proves nothing about safety on a real wheel.")
    if args.out:
        save(args.out, report(results, seed=args.seed, images=images, settings={"quantum us": lab.quantum / 1e6}))
    return int(any(r.status in (FAIL, UNSUPPORTED) for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
