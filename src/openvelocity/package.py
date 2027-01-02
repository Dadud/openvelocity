"""One file with everything OpenVelocity puts on the wheel. Reading and making it is offline; it sends nothing.

    python -m openvelocity.package FILE.ovfw [--archive DIR]      # what is in it, and whether it is whole

A `.ovfw` file is an ordinary zip with a list of contents that names each part's place, size and SHA-256. It holds only our own work:
the page file of the screen also holds the maker's pages, so the package carries ours alone, and they are put into the
owner's copy when needed. `tools/make_package.py` builds one.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

from . import config, dashboard, installer, screen_update
from .updater_sim import PackageError

FORMAT = 2
LIST = "contents.json"
MOST = 32 * 1024 * 1024
PARTS = {  # name: where it goes, and how far it is
    "main.bin": ("main chip", "can be installed, with the owner's yes each time (decision 0012)"),
    "panel.bin": ("panel chip", "can be installed from the app. Never run on a real panel. The wheel works with stock's too"),
    "radio.bin": ("radio chip", "can be installed from the app. Never run on a real chip. The wheel works with stock's too"),
    "pedals.bin": ("pedals, over their own USB plug", "can be installed from the app. Never run on real pedals. The wheel works with stock's too"),
    "rim.bin": ("rim", "not installed yet: in simulation only, and it needs a way in (docs/firmware/rim.md)"),
    "motor.bin": ("motor chip", "LOCKED: no tool installs it until the motor's safety gate is met (docs/safety.md)"),
    "screen-pictures.icl": ("screen, slots 48 to 59", "can be written from the app while the wheel runs stock (decision 0013). Never on a real screen yet"),
    "screen-pages.json": ("screen, slot 14, inside the owner's own page file", "as the pictures"),
}


@dataclass(frozen=True)
class Package:
    version: str
    parts: dict[str, bytes]

    @property
    def main(self) -> bytes:
        return self.parts["main.bin"]

    def screen(self, show: bytes, start: bytes) -> tuple[screen_update.Step, screen_update.Step]:
        """Both steps for the screen. `show` and `start` are the owner's 14ShowFile.bin and 22_Config.bin."""
        told = json.loads(self.parts["screen-pages.json"])
        if dashboard.in_use(show, start, told["always"]):
            raise PackageError("the screen files use a variable our pages need")
        pages = {int(n): [bytes.fromhex(r) for r in records] for n, records in told["pages"].items()}
        return screen_update.plan(self.parts["screen-pictures.icl"], dashboard.new_show(show, pages))


CHIPS = [name for name in PARTS if name.endswith(".bin")]


def overview(package: Package) -> list[dict]:
    """For the app's page: what is in it, and which parts can go on a wheel today."""
    return [{"name": name, "place": PARTS[name][0], "bytes": len(package.parts[name]),
             "state": "can be installed" if name in ("main.bin", "panel.bin", "radio.bin", "pedals.bin") else "locked" if name == "motor.bin" else "not yet"}
            for name in CHIPS]


def make(parts: dict[str, bytes]) -> bytes:
    """The same parts always give the same file."""
    if set(parts) != set(PARTS):
        raise PackageError("a package needs exactly these parts: " + ", ".join(PARTS))
    version = installer.build_name(installer.check_program(parts["main.bin"]))
    if not version:
        raise PackageError("the main program doesn't say its version")
    contents = {"kind": "OpenVelocity firmware", "format": FORMAT, "version": version, "for": "VelocityOne Race for PC and Xbox, stock "
                + installer.STOCK_VERSION, "parts": {n: {"place": PARTS[n][0], "bytes": len(d), "sha256": installer.fingerprint(d)}
                                                     for n, d in parts.items()}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in {LIST: json.dumps(contents, indent=1).encode(), **parts}.items():
            entry = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
            entry.create_system, entry.external_attr = 3, 0o644 << 16
            z.writestr(entry, data)   # stored as it is: the same bytes with every version of Python
    return out.getvalue()


def read(data: bytes) -> Package:
    """A whole package, or PackageError. Nothing is unpacked to disk."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if sorted(names) != sorted([LIST, *PARTS]) or sum(i.file_size for i in z.infolist()) > MOST:
                raise PackageError("this isn't an OpenVelocity package, or one from another version")
            contents = json.loads(z.read(LIST))
            parts = {n: z.read(n) for n in PARTS}
        if contents["kind"] != "OpenVelocity firmware" or contents["format"] != FORMAT:
            raise PackageError("this package needs another version of OpenVelocity")
        for name, part in parts.items():
            told = contents["parts"][name]
            if told["bytes"] != len(part) or told["sha256"] != hashlib.sha256(part).hexdigest():
                raise PackageError(f"{name} is damaged. Download or build the package again")
        version = contents["version"]
    except (zipfile.BadZipFile, KeyError, TypeError, ValueError, NotImplementedError, RuntimeError) as exc:
        raise exc if isinstance(exc, PackageError) else PackageError("this file is damaged, or isn't an OpenVelocity package") from exc
    if installer.build_name(installer.check_program(parts["main.bin"])) != version:
        raise PackageError("the package and its main program name different versions")
    return Package(version, parts)


def main_program(path: Path) -> bytes:
    """The main program out of a package, or a bare one."""
    data = path.read_bytes()
    return read(data).main if data[:2] == b"PK" else data


def chip_program(path: Path, name: str) -> bytes:
    """The control panel's or the radio's program. Only out of a package, because it goes on together with the main program."""
    data = path.read_bytes()
    if data[:2] != b"PK":
        raise PackageError("this chip's program is only taken out of a firmware file")
    return read(data).parts[f"{name}.bin"]


def pedals_program(path: Path) -> bytes:
    """The pedals' program out of a package, or a bare one."""
    data = path.read_bytes()
    return read(data).parts["pedals.bin"] if data[:2] == b"PK" else data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m openvelocity.package", description="Look into an OpenVelocity package.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--archive", help="the private firmware archive, to check the screen part against the owner's files")
    args = parser.parse_args(argv)
    try:
        package = read(args.file.read_bytes())
        print(f"{package.version}. Every part is whole.\n")
        for name, (place, state) in PARTS.items():
            print(f"{name:20} {len(package.parts[name]):>9,} bytes  {place}\n{'':20} {state}")
        if args.archive:
            folder = Path(config.resolve_archive(args.archive)) / "firmware"
            steps = package.screen((folder / "14ShowFile.bin").read_bytes(), (folder / "22_Config.bin").read_bytes())
            print("\nThe screen part fits the files in the archive: " + ", ".join(f"{len(s.blocks)} blocks of {s.name}" for s in steps) + ".")
        approved = installer.fingerprint(package.main) == installer.APPROVED["ours"]
        print(f"\nThe install tool {'accepts' if approved else 'does NOT accept'} this main program for a real wheel.")
    except (PackageError, installer.InstallError, screen_update.ScreenError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
