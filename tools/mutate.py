"""Plant small bugs, one at a time, and see whether the tests notice.

    python tools/mutate.py openfw/main/force.c --tests tests/test_main_force.py [--count 20] [--seed 0]

Each bug is made in a copy of the repository, never here. A bug that survives means either that no
test looks there, or that the change makes no difference. Read each one before writing a test.
Exit code 1 if any survived. Offline.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SWAPS = {"<=": "<", ">=": ">", "==": "!=", "!=": "==", "&&": "||", "||": "&&", "<": "<=", ">": ">=", "+": "-", "-": "+",
         " and ": " or ", " or ": " and ", "not ": "", "True": "False", "False": "True"}
TOKEN = re.compile(r"->|<<=?|>>=?|\+\+|--|[+\-*/|&^%]=|<=|>=|==|!=|&&|\|\||\*\*|(?<= )[<>+\-](?= )"
                   r"| and | or |\bnot |\bTrue\b|\bFalse\b|\b\d+(?:\.\d+)?(?=u?\b)")
STATEMENT = re.compile(r"^\s+[^\s#/*].*[^;];\s*(/\*.*\*/)?$")


def _code(text: str, python: bool) -> str:
    """The same length, with comments and strings blanked so nothing is planted there."""
    marks = r'"""[\s\S]*?"""|#[^\n]*' if python else r"/\*[\s\S]*?\*/|//[^\n]*|^\s*#[^\n]*"
    return re.sub(marks + r'|"(?:\\.|[^"\\\n])*"', lambda m: re.sub(r"[^\n]", "\0", m[0]), text, flags=re.M)


def mutants(text: str, python: bool) -> Iterator[tuple[int, str, str]]:
    """(line, what, the changed text) for every bug this knows how to plant."""
    code = _code(text, python)
    for m in TOKEN.finditer(code):
        old = m[0]
        new = str(int(old) + 1) if old.isdigit() else SWAPS.get(old)
        if new is not None:
            line = code.count("\n", 0, m.start()) + 1
            yield line, f"{old.strip()} became {new.strip() or 'nothing'}", text[:m.start()] + new + text[m.end():]
    if not python:
        at = 0
        for number, line in enumerate(code.splitlines(keepends=True), 1):
            if STATEMENT.match(line) and not re.match(r"\s+(static |const |u8 |u16 |u32 |s32 |int |struct |return|for )", line):
                yield number, "statement removed", text[:at] + ";" + "\n" * line.endswith("\n") + text[at + len(line):]
            at += len(line)


def _copy(to: Path) -> None:
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, check=True, capture_output=True, text=True)
    for name in names.stdout.splitlines():
        if (ROOT / name).is_file():
            (to / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, to / name)


def _run(folder: Path, tests: list[str], pick: str, limit: float) -> str:
    env = {**os.environ, "PYTHONPATH": str(folder / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *tests, *(["-k", pick] if pick else [])]
    try:
        done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return "caught (never ended)"
    if done.returncode == 0:
        return "survived"
    if done.returncode != 1:
        return "no result: " + (done.stdout + done.stderr)[-200:]
    failed = re.search(r"^(?:FAILED|ERROR) \S*::(\S+)", done.stdout, re.M)
    return "caught by " + (failed[1] if failed else "an error")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="the source file to damage, from the repository root")
    parser.add_argument("--tests", nargs="+", required=True)
    parser.add_argument("-k", dest="pick", default="", help="as in pytest")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--limit", type=float, default=120, help="seconds per bug")
    args = parser.parse_args(argv)
    text = (ROOT / args.file).read_text(encoding="utf-8")
    all_of_them = list(mutants(text, args.file.endswith(".py")))
    chosen = sorted(random.Random(args.seed).sample(all_of_them, min(args.count, len(all_of_them))))

    def one(mutant: tuple[int, str, str] | None) -> str:
        with tempfile.TemporaryDirectory(prefix="mutate-") as name:
            folder = Path(name)
            _copy(folder)
            if mutant:
                (folder / args.file).write_text(mutant[2], encoding="utf-8")
            return _run(folder, args.tests, args.pick, args.limit)

    if (clean := one(None)) != "survived":
        parser.error(f"the tests don't pass without a bug: {clean}")
    survived = 0
    with ThreadPoolExecutor(args.jobs) as pool:
        for (line, what, _), result in zip(chosen, pool.map(one, chosen)):
            survived += result == "survived"
            print(f"{args.file}:{line}: {what}: {result}", flush=True)
    print(f"{len(chosen) - survived} of {len(chosen)} planted bugs noticed, out of {len(all_of_them)} possible")
    return int(survived > 0)


if __name__ == "__main__":
    raise SystemExit(main())
