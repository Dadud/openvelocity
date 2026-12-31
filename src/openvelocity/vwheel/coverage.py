"""Which of our program's instructions and branches the scenarios really ran.

    python -m openvelocity.vwheel generated/openfw --coverage

A scenario that passes says nothing about code it never reached. This reads the compiled programs
with objdump and compares them with every step the simulated chips took. Running a line is not
checking it: `tools/mutate.py` asks whether anything would notice if it were wrong.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import subprocess

Edges = set[tuple[int, int]]
LINE = re.compile(r"^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(\S+)\s*(.*)$")
START = re.compile(r"^([0-9a-f]+) <(.+)>:$")
CONDITION = re.compile(r"^(b(eq|ne|cs|cc|hs|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)(\.[nw])?|cbn?z)$")


@dataclass
class Function:
    name: str
    instructions: set[int] = field(default_factory=set)
    branches: set[int] = field(default_factory=set)
    ran: int = 0
    both_ways: int = 0


def functions(elf: Path, objdump: str) -> list[Function]:
    text = subprocess.run([objdump, "-d", "-j", ".text", str(elf)], check=True, capture_output=True, text=True).stdout
    found: list[Function] = []
    for line in text.splitlines():
        if start := START.match(line):
            found.append(Function(start[2]))
        elif found and (m := LINE.match(line)) and not m[3].startswith("."):  # constants show as .word
            at = int(m[1], 16)
            found[-1].instructions.add(at)
            if CONDITION.match(m[3]):
                found[-1].branches.add(at)
    return [f for f in found if f.instructions]


def measure(found: list[Function], edges: Edges) -> list[Function]:
    ran = {a for a, _ in edges}
    ways: dict[int, set[int]] = {}
    for a, b in edges:
        ways.setdefault(a, set()).add(b)
    for f in found:
        f.ran = len(f.instructions & ran)
        f.both_ways = sum(len(ways.get(at, ())) > 1 for at in f.branches)
    return found


def summary(found: list[Function]) -> dict[str, float | int | list[str]]:
    def percent(part: int, whole: int) -> float:
        return round(100 * part / whole, 1) if whole else 100.0
    return {"instructions percent": percent(sum(f.ran for f in found), sum(len(f.instructions) for f in found)),
            "branches both ways percent": percent(sum(f.both_ways for f in found), sum(len(f.branches) for f in found)),
            "functions": len(found), "never ran": sorted(f.name for f in found if not f.ran)}
