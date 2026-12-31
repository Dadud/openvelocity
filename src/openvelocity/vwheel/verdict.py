"""What a simulated run may claim. A pass needs more than a program that did the right thing.

PASS          it held, and nothing the run used was missing from the model
FAIL          it did not hold, or the program misused the chip
INCONCLUSIVE  the answer depends on numbers or behavior nobody knows
UNSUPPORTED   the program used hardware that isn't modelled, so any answer would be made up
BLOCKED       something needed to run it isn't here, such as a private file

No result says anything about safety on a real wheel, and each lists what it rests on.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess

from .world import World

PASS, FAIL, INCONCLUSIVE, UNSUPPORTED, BLOCKED = "PASS", "FAIL", "INCONCLUSIVE", "UNSUPPORTED", "BLOCKED"
CLAIMS = {
    "logic": "what our compiled programs do",
    "timing": "when they do it, with average instruction times",
    "recovery": "what is left after something goes wrong",
    "physics": "how a motor and supply might respond, with guessed numbers",
}
NEVER_MODELLED = [
    "the complete stock programs, which have not been tried yet", "exact instruction and bus timing", "electrical noise, levels and heat of the chips",
    "torque ripple, magnetic saturation and the motor's switching stage", "the radio and rim programs",
    "Windows, game drivers and USB bus errors", "the base loader's missing part, which is a stand-in with guesses",
]


@dataclass
class Result:
    name: str
    claim: str
    status: str
    text: str
    measured: dict[str, float | int | str | None] = field(default_factory=dict)
    limits: dict[str, float | int | str] = field(default_factory=dict)
    assumes: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def judge(name: str, claim: str, held: bool | None, text: str, world: World | None = None, *,
          assumes: tuple[str, ...] = (), **more) -> Result:
    """`held` is None when the model can't decide. Physics never passes while its numbers are guesses (A-10)."""
    if claim not in CLAIMS:
        raise ValueError(f"unknown kind of claim {claim!r}")
    missing = list(world.missing) if world else []
    misuse = list(world.misuse) if world else []
    status = (UNSUPPORTED if missing else FAIL if misuse or held is False
              else INCONCLUSIVE if held is None or claim == "physics" else PASS)
    return Result(name, claim, status, text, assumes=sorted({*(world.assumed if world else ()), *assumes}),
                  problems=missing + misuse, **more)


def _commit() -> str:
    try:
        here = Path(__file__).parent
        run = lambda *a: subprocess.run(["git", *a], cwd=here, capture_output=True, text=True, check=True).stdout.strip()
        return run("rev-parse", "HEAD") + (" with local changes" if run("status", "--porcelain", "-uno") else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def report(results: list[Result], *, seed: int, images: dict[str, bytes], settings: dict) -> dict:
    return {
        "what": "simulation only; proves nothing about safety or behavior on a real wheel",
        "commit": _commit(),
        "seed": seed,
        "images": {name: hashlib.sha256(data).hexdigest() for name, data in images.items()},
        "settings": settings,
        "never modelled": NEVER_MODELLED,
        "results": [asdict(r) for r in results],
    }


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n", encoding="utf-8")
