#!/usr/bin/env python3
"""Put the app and the firmware into one folder that starts with a double click. Offline: no device writes.

    python tools/build_app.py generated/app
    python tools/make_release.py FIRMWARE.ovfw generated/app OUT.zip

The zip holds only our own work. The stock firmware, the way back, stays on the owner's computer.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from openvelocity import installer, package  # noqa: E402

README = """{version}, a private test release

It can cost the wheel. There is no backup of its chips, and nobody has tried the rescue on a wheel
whose program doesn't start. Don't pass this on: it shows the stock wheel's USB number, so games know the wheel. Keep the stock Tuner closed.

1. Unpack the whole folder, then start OpenVelocity.exe. Nothing has to be installed.
   Windows may warn that it doesn't know the program, because it isn't signed. "More info" shows the button that runs it.
2. Live shows your controls. It works with stock too, and sends nothing.
3. Firmware installs OpenVelocity and puts stock back. With stock on the wheel it does the main chip,
   the control panel and the radio in one go. "Only on the main chip" leaves the other two alone.
   Twice the wheel refused the radio when it was started from OpenVelocity. Starting from stock is untried.
   It asks you once, then Windows asks for permission. The rest happens in the app's window.
   It needs USBPcap, and your own copy of the stock firmware {stock}:
   D:\\Projects\\velocityone-firmware is found by itself. Otherwise choose {file} on the Firmware page.
   The pedals have a part of their own there. Plug their USB cable into the computer, not the wheel.
   Our pedals, panel and radio programs have never run on the real parts. The pedals' way back needs {pedals}.
   If the rim or pedals go quiet after an install, put stock back on the wheel, then run the Tuner's Part One.
   Our screen design has its own two buttons there. They need stock on the wheel. Press 1, look at the screen: nothing
   may have changed. Then press 2. If the screen stays blank or torn, run the Tuner's Part Two.
4. Settings works once OpenVelocity runs on the wheel.

After the install, hands off first, and stop at the first surprise:
  a. Dark wheel? Hold its power button for one second.
  b. It centers itself once and stands still. The dash shows OPEN, the force you chose and 900.
  c. Live says "Connected: OpenVelocity". If not within half a minute, put stock back.
  d. Steering, pedals, paddles and every button show in Live. Then the menu: hold SELECT, D-pad, A, B.
  e. Settings: change the brightness, save, and see the dash change.
  f. One game, both hands on the rim. Set force to 50% first: the wheel keeps the last setting, also after an install.

What runs on the wheel: our program on the main chip, and on the control panel, radio and pedals once you install it
there. The rim and motor keep stock. Our programs for them are in the firmware file. The motor's is locked until someone qualified has
checked it on a test rig.

If the wheel turns hard or doesn't stop, pull the adapter. Don't hold the rim.
Everything else that can go wrong is on the Firmware page.
"""


def files(firmware: bytes, app: Path) -> dict[str, bytes]:
    whole = package.read(firmware)
    if (installer.fingerprint(whole.main) != installer.APPROVED["ours"]
            or installer.fingerprint(whole.parts["pedals.bin"]) != installer.PEDALS_APPROVED["ours"]
            or installer.fingerprint(whole.parts["panel.bin"]) != installer.PANEL_APPROVED):
        raise SystemExit("error: this isn't the approved build (installer.APPROVED)")
    number = whole.version.split()[1]
    readme = README.format(version=whole.version, stock=installer.STOCK_VERSION, file=installer.STOCK_FILE,
                           pedals=installer.PEDALS_FILE)
    found = {"Read me first.txt": readme,
             "stock/Put the stock file here.txt": f"{installer.STOCK_FILE}, version {installer.STOCK_VERSION}\n"}
    out = {name: text.replace("\n", "\r\n").encode("ascii") for name, text in found.items()}
    out[f"firmware/openvelocity-{number}.ovfw"] = firmware
    out["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    if not (app / "OpenVelocity.exe").is_file():
        raise SystemExit("error: build the program first (tools/build_app.py)")
    for path in sorted((ROOT / "src" / "openvelocity").glob("*.py")):
        if (app / "app" / "openvelocity" / path.name).read_bytes() != path.read_bytes():
            raise SystemExit("error: the program is older than the source. Build it again")
    out.update({p.relative_to(app).as_posix(): p.read_bytes() for p in sorted(app.rglob("*")) if p.is_file()})
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("app", type=Path, help="the folder from build_app.py")
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files(args.firmware.read_bytes(), args.app).items():
            entry = zipfile.ZipInfo(f"{args.out.stem}/{name}", (2027, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(entry, data)
    data = args.out.read_bytes()
    print(f"{args.out.name}: {len(data):,} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
