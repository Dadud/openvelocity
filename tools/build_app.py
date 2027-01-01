#!/usr/bin/env python3
"""Build the Windows program: OpenVelocity.exe and the folder "app" beside it. Works on Linux and on Windows.

    python tools/build_app.py OUTFOLDER [--downloads FOLDER]

Needs Python 3.13 (its compiled files go into the program), Pillow for the icon and the MinGW-w64 compiler. What isn't ours is
downloaded once and has to match the SHA-256 below (decision 0017). No device is touched.
"""
from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
import py_compile
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "tools" / "desktop"
PYPI = "https://pypi.org/simple/"
PYTHON = ("python.3.13.17.nupkg", "https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg",
          "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5")
PARTS = {  # file on PyPI: SHA-256
    "bottle-0.13.5-py2.py3-none-any.whl": "34b4b21ca35a387d7870a5d05550620eb4eedc19210b8746040f809358f7ffa8",
    "cffi-2.1.1-cp313-cp313-win_amd64.whl": "1aa5645c30469b09530c4ebca77ebf8f17618293c58f8549cb1a543a50236e7d",
    "clr_loader-0.3.1-py3-none-any.whl": "cbad189de20d202a7d621956b0fc38049e13c9bf7ca2923441eff725cd121aa1",
    "proxy_tools-0.1.0.tar.gz": "ccb3751f529c047e2d8a58440d86b205303cf0fe8146f784d1cbcd94f0a28010",
    "pycparser-3.13-py3-none-any.whl": "45f3f62c019d9db141bffdf06f487b8c9407ba655e03e2718ef4e7f9b53b71d0",
    "pythonnet-3.2.1-cp311.cp312.cp313.cp314.cp315-none-any.whl": "dd5668b74b0c903d9a24e1ba86f728fc490f8e919d56b3c24bf06739b9ee2b7f",
    "pywebview-6.2.1-py3-none-any.whl": "9d07275f53894ab4d5e2e0e996227193e7187dec276d9b624dccbce029216b46",
    "typing_extensions-4.16.0-py3-none-any.whl": "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",
}
NOT_NEEDED = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "venv", "site-packages", "__pycache__", "pydoc_data"}
NO_DLL = {"_sqlite3.pyd", "sqlite3.dll", "_wmi.pyd", "winsound.pyd", "python.cat"}


def fetch(name: str, sha: str, store: Path, url: str = "") -> bytes:
    path = store / name
    if not path.exists():
        if not url:
            project = name.split("-")[0]
            with urllib.request.urlopen(f"{PYPI}{project.replace('_', '-')}/") as page:   # the index names the file's address
                text = page.read().decode()
            at = text.index(sha)
            url = text[text.rindex('href="', 0, at) + 6:at].split("#")[0]
        with urllib.request.urlopen(url) as got:
            path.write_bytes(got.read())
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise SystemExit(f"error: {name} isn't the file on record")
    return data


def compiled(source: bytes, name: str) -> bytes:
    """Bytecode that is never checked against its source, so nothing is written into the folder later."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "x.py"
        path.write_bytes(source)
        out = py_compile.compile(str(path), str(Path(folder) / "x.pyc"), dfile=name, doraise=True,
                                 invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        return Path(out).read_bytes()


def put(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if path.suffix == ".py":
        put(path.parent / "__pycache__" / f"{path.stem}.{sys.implementation.cache_tag}.pyc", compiled(data, path.name))


def python(app: Path, store: Path) -> None:
    library = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(fetch(PYTHON[0], PYTHON[2], store, PYTHON[1]))) as z, zipfile.ZipFile(library, "w", zipfile.ZIP_DEFLATED) as out:
        for name in sorted(z.namelist()):
            path = Path(name)
            if name.startswith("tools/Lib/") and name.endswith(".py") and not NOT_NEEDED & set(path.parts):
                inside = name.removeprefix("tools/Lib/")
                out.writestr(zipfile.ZipInfo(inside + "c", (2027, 1, 1, 0, 0, 0)), compiled(z.read(name), inside), zipfile.ZIP_DEFLATED)
            elif path.parent.as_posix() == "tools/DLLs" and path.name not in NO_DLL:
                put(app / "DLLs" / path.name, z.read(name))
            elif name in ("tools/python313.dll", "tools/python3.dll", "tools/vcruntime140.dll"):
                put(app / path.name, z.read(name))
            elif name == "tools/LICENSE.txt":
                put(app / "licenses" / "python.txt", z.read(name))
    put(app / "python313.zip", library.getvalue())
    put(app / "python313._pth", b"python313.zip\r\nDLLs\r\nsite\r\n.\r\n")   # these places only, whatever else the computer has


def packages(app: Path, store: Path) -> None:
    for name, sha in PARTS.items():
        data, project = fetch(name, sha, store), name.split("-")[0]
        if name.endswith(".tar.gz"):
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                found = {m.name.split("/", 1)[1]: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}  # type: ignore[union-attr]
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                found = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        for path, body in found.items():
            if ".data/" in path or path.endswith((".rst", ".h")) or "_pyinstaller" in path:
                continue
            if ".dist-info/" in path or ".egg-info/" in path or path in ("setup.py", "PKG-INFO", "setup.cfg", "MANIFEST.in"):
                if "LICEN" in path.upper() or path.endswith("/METADATA") or path == "PKG-INFO":
                    put(app / "licenses" / f"{project}-{Path(path).name}", body)
            elif not any(part in path for part in ("win-arm64", "win-x86", ".x86.", "/x86/", ".jar", "platforms/android", "platforms/cocoa")):
                put(app / "site" / path, body)


def icon() -> bytes:
    """The wheel from the app's corner, drawn large and made small."""
    from PIL import Image, ImageDraw

    big = Image.new("RGBA", (1024, 1024))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle((0, 0, 1023, 1023), 220, fill="#12141a")
    d.ellipse((140, 140, 884, 884), outline="#5aa56a", width=120)
    d.rectangle((200, 440, 824, 560), fill="#5aa56a")
    d.rectangle((452, 520, 572, 830), fill="#5aa56a")
    d.ellipse((392, 392, 632, 632), fill="#e8eaed")
    out = io.BytesIO()
    big.save(out, "ICO", sizes=[(n, n) for n in (16, 20, 24, 32, 48, 64, 256)])
    return out.getvalue()


def ours(app: Path) -> None:
    for path in sorted((ROOT / "src" / "openvelocity").glob("*.py")):   # without the virtual wheel, which the app doesn't use
        put(app / "openvelocity" / path.name, path.read_bytes())


def launcher(out: Path, version: tuple[int, int, int]) -> None:
    prefix = "x86_64-w64-mingw32-" if shutil.which("x86_64-w64-mingw32-windres") else ""
    numbers, text = ",".join(map(str, version)) + ",0", ".".join(map(str, version))
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        (folder / "app.ico").write_bytes(icon())
        shutil.copyfile(HERE / "openvelocity.manifest", folder / "app.manifest")
        (folder / "app.rc").write_text(f"""1 ICON "app.ico"
1 24 "app.manifest"
1 VERSIONINFO
FILEVERSION {numbers}
PRODUCTVERSION {numbers}
BEGIN
 BLOCK "StringFileInfo" BEGIN BLOCK "040904B0" BEGIN
  VALUE "FileDescription", "OpenVelocity"
  VALUE "ProductName", "OpenVelocity"
  VALUE "FileVersion", "{text}"
  VALUE "ProductVersion", "{text}"
  VALUE "OriginalFilename", "OpenVelocity.exe"
 END END
 BLOCK "VarFileInfo" BEGIN VALUE "Translation", 0x409, 1200 END
END
""", encoding="ascii")
        subprocess.run([prefix + "windres", "app.rc", "app.o"], cwd=folder, check=True)
        subprocess.run([prefix + "gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-municode", "-mwindows", "-static", "-s", "-Wl,--no-insert-timestamp",
                        str(HERE / "launcher.c"), "app.o", "-o", "app.exe"], cwd=folder, check=True)
        put(out / "OpenVelocity.exe", (folder / "app.exe").read_bytes())
    # Files from a downloaded zip are marked as such, and .NET then refuses them unless the program says that it is fine with that.
    put(out / "OpenVelocity.exe.config", b"""<?xml version="1.0" encoding="utf-8"?>
<configuration><startup><supportedRuntime version="v4.0"/></startup><runtime><loadFromRemoteSources enabled="true"/></runtime></configuration>
""")


def build(out: Path, store: Path, version: tuple[int, int, int] = (0, 1, 3)) -> None:
    if sys.version_info[:2] != (3, 13):
        raise SystemExit("error: this needs Python 3.13, the version inside the program")
    store.mkdir(parents=True, exist_ok=True)
    app = out / "app"
    if app.exists():
        shutil.rmtree(app)
    python(app, store)
    packages(app, store)
    ours(app)
    launcher(out, version)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--downloads", type=Path, default=ROOT / "generated" / "downloads")
    args = parser.parse_args(argv)
    build(args.out, args.downloads)
    files = [p for p in args.out.rglob("*") if p.is_file()]
    print(f"{args.out}: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
