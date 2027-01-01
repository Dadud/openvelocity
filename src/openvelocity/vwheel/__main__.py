"""Run our two programs on the virtual wheel.

    python openfw/build.py generated/openfw
    python -m openvelocity.vwheel generated/openfw [SCENARIO ...] [--seed N] [--out REPORT.json]

Exit code 1 if anything fails or needs hardware that isn't modelled. No device access.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil

from . import coverage
from .scenarios import SCENARIOS, Lab
from .verdict import FAIL, UNSUPPORTED, Result, judge, report, save
from .world import Unmodelled


def one(job: tuple[str, Lab]) -> tuple[Result, dict]:
    name, lab = job
    try:
        return SCENARIOS[name](lab), lab.ran or {}
    except Unmodelled as problem:
        result = judge(name, "logic", False, "Stopped at hardware nobody has modelled.")
        result.status, result.problems = UNSUPPORTED, [str(problem)]
        return result, lab.ran or {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="openvelocity.vwheel", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="holds panel.bin and main.bin")
    parser.add_argument("scenario", nargs="*", help=f"any of: {', '.join(SCENARIOS)}. Default: all")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=None)
    parser.add_argument("--stock", type=Path, help="your own copy of the stock base file, for the runs that need it")
    parser.add_argument("--rim", type=Path, help="your own copy of the stock rim file, for stock-rim")
    parser.add_argument("--pedals", type=Path, help="your own copy of the stock pedals file, for the own-pedals runs beside stock's")
    parser.add_argument("--coverage", action="store_true", help="say how much of each program ran")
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
    radio, own_rim, own_pedals, own_motor = ((args.folder / f"{name}.bin") for name in ("radio", "rim", "pedals", "motor"))
    lab = Lab(images["panel"], images["main"], args.seed, stock=args.stock.read_bytes() if args.stock else None,
              rim=args.rim.read_bytes() if args.rim else None, radio=radio.read_bytes() if radio.is_file() else None,
              own_rim=own_rim.read_bytes() if own_rim.is_file() else None,
              pedals=args.pedals.read_bytes() if args.pedals else None, own_pedals=own_pedals.read_bytes() if own_pedals.is_file() else None,
              own_motor=own_motor.read_bytes() if own_motor.is_file() else None,
              ran={} if args.coverage else None)
    results, ran = [], {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for r, steps in pool.map(one, [(name, lab) for name in args.scenario or SCENARIOS]):
            results.append(r)
            for name, edges in steps.items():
                ran.setdefault(name, set()).update(edges)
            print(f"{r.status:<13} {r.name} ({r.claim})\n              {r.text}")
            if r.measured:
                print("              " + ", ".join(f"{k}: {v}" for k, v in r.measured.items()))
            for problem in r.problems:
                print(f"              problem: {problem}", flush=True)
    covered = {}
    for name, edges in sorted(ran.items()):
        objdump, elf = shutil.which("arm-none-eabi-objdump"), args.folder / f"{name}.elf"
        if not objdump or not elf.is_file():
            parser.error(f"--coverage needs arm-none-eabi-objdump and {elf}")
        covered[name] = coverage.summary(coverage.measure(coverage.functions(elf, objdump), edges))
        print(f"\n{name}: " + ", ".join(f"{k} {', '.join(v) or 'none' if isinstance(v, list) else v}" for k, v in covered[name].items()))
    print("\nSimulation only. This proves nothing about safety on a real wheel.")
    if args.out:
        save(args.out, report(results, seed=args.seed, images=images, settings={"quantum us": lab.quantum / 1e6, "coverage": covered}))
    return int(any(r.status in (FAIL, UNSUPPORTED) for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
