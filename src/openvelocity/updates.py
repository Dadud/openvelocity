"""The firmware page of the companion app. It looks, explains, and starts the one tool that may write (`real_link.py`). It sends nothing itself.

The Windows program starts itself a second time, as administrator and without a window (`desktop.change`), after a person pressed the
button under the warning. The browser version can't tell a person's click from another program's, so there the tool runs in a command
window (`update_window.py`) and asks for a typed sentence (decision 0016).
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Protocol

from . import cable, config, installer, inventory, package, screen_update

GOALS = ("ours", "stock")
PARTS = {"wheel": "update.json", "panel": "update.json", "radio": "update.json", "chips": "update.json", "pedals": "pedals.json"}   # what can be updated, and the note the tool keeps for it
WINDOW = Path(__file__).with_name("update_window.py")
FRESH = 5.0   # s. The helper writes how far it is twice a second


def how_far(notes: Path) -> dict:
    """What the helper last wrote about itself. It also counts when this app was started again in the middle."""
    path = notes / installer.HOW_FAR
    part, code = 0.0, None
    try:
        fresh = abs(time.time() - path.stat().st_mtime) < FRESH
        with suppress(ValueError, KeyError, TypeError):   # read while it was being written: still a sign of life
            found = json.loads(path.read_text(encoding="utf-8"))
            part, code = float(found["part"]), found["code"]
        return {"part": part, "code": code, "alive": code is None and fresh}
    except OSError:   # none yet
        return {"part": 0.0, "code": None, "alive": False}


class UpdateProblem(Exception):
    """Nothing was started. The message is safe to show."""


class Window(Protocol):
    def open(self) -> bool: ...


def find_stock(places: list[Path], part: str = "wheel") -> tuple[Path | None, str]:
    """The owner's copy of the stock firmware, the way back. Nothing can start without it."""
    problem = ""
    load, version = ((installer.load_pedals_file, installer.PedalsInstaller.stock_version) if part == "pedals" else
                     (installer.load_stock_file, installer.STOCK_VERSION))
    if part == "pedals":
        places = [path.with_name(installer.PEDALS_FILE) for path in places]
    if part in installer.SCREEN:
        places = [path.with_name(installer.SCREEN_FILE) for path in places]
        load, version = installer.load_screen_files, "and 22_Config.bin"
    for path in places:
        try:
            load(path)
            return path, ""
        except installer.InstallError as exc:
            if path.exists():
                problem = str(exc)
    return None, problem or (f"Your copy of the stock firmware isn't here. Put {places[-1].name} {version} "
                             f"into this folder: {places[-1].parent.name}")


def usual_places(app: Path) -> list[Path]:
    return [Path(config.resolve_archive()) / inventory.FIRMWARE_DIRNAME / installer.STOCK_FILE, app / "stock" / installer.STOCK_FILE]


def open_window(arguments: list[str]) -> Window:
    """Start the tool as administrator. Windows asks the person."""
    if sys.platform != "win32":
        raise UpdateProblem("A real wheel can only be changed from Windows.")
    import ctypes
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    shell, kernel = ctypes.WinDLL("shell32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    shell.ShellExecuteExW.argtypes, shell.ShellExecuteExW.restype = [ctypes.POINTER(Info)], wintypes.BOOL
    kernel.WaitForSingleObject.argtypes, kernel.WaitForSingleObject.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
    info = Info(cbSize=ctypes.sizeof(Info), fMask=0x40, hwnd=user.GetForegroundWindow(), lpVerb="runas",  # 0x40: give us the process. The window: or the question hides
                lpFile=sys.executable, lpParameters=subprocess.list2cmdline(arguments), nShow=1)
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        raise UpdateProblem("You said no to Windows, so nothing was started." if ctypes.get_last_error() == 1223 else
                            "Windows couldn't start the update. Nothing was changed.")

    class Process:
        def open(self) -> bool:
            return bool(info.hProcess) and kernel.WaitForSingleObject(info.hProcess, 0) == 0x102  # still running

    return Process()


class Updates:
    def __init__(self, firmware: Path | None, notes: Path, look: Callable[[], installer.Seen], places: list[Path],
                 window: Callable[[list[str]], Window] = open_window, recorder: Callable[[], bool] = cable.RECORDER.exists,
                 look_pedals: Callable[[], installer.Seen] = lambda: installer.Seen(installer.GONE),
                 look_rim: Callable[[], installer.Seen] = lambda: installer.Seen(installer.GONE),
                 way: tuple[str, ...] = (str(WINDOW),)):
        self.way = way   # how the tool is started
        self.looks = {"pedals": look_pedals, "rim": look_rim}
        self.firmware, self.notes, self.look, self.places = firmware, notes, look, places
        self._open, self._recorder = window, recorder
        self._window: Window | None = None
        self._lock = threading.Lock()
        self._read: package.Package | None = None

    @property
    def busy(self) -> bool:
        """Is an update running? The app keeps its hands off the wheel then."""
        return self._window is not None and self._window.open() or how_far(self.notes)["alive"]

    def _package(self) -> package.Package:
        if self.firmware is None:
            raise UpdateProblem("There is no firmware file with this app.")
        if self._read is None:
            try:
                self._read = package.read(self.firmware.read_bytes())
                if (installer.fingerprint(self._read.main) != installer.APPROVED["ours"]
                        or installer.fingerprint(self._read.parts["pedals.bin"]) != installer.PEDALS_APPROVED["ours"]
                        or installer.fingerprint(self._read.parts["screen-pictures.icl"]) != screen_update.APPROVED["pictures"]
                        or any(installer.fingerprint(self._read.parts[f"{n}.bin"]) != chip.approved() for n, chip in installer.CHIPS.items())):
                    self._read = None
                    raise UpdateProblem("This firmware file isn't the one this app was made for.")
            except (package.PackageError, installer.InstallError, OSError) as exc:
                raise UpdateProblem(f"The firmware file can't be used: {exc}") from exc
        return self._read

    def state(self) -> dict:
        problems = []
        found: dict = {"busy": self.busy, "version": None, "parts": []}
        try:
            whole = self._package()
            found.update(version=whole.version, parts=package.overview(whole))
        except UpdateProblem as exc:
            problems.append(str(exc))
        stock, problem = find_stock(self.places)
        if not stock:
            problems.append(problem)
        if not self._recorder():
            problems.append("USBPcap isn't installed. The update needs it to hear the wheel's answers.")
        try:
            found["progress"] = (self.notes / installer.PROGRESS).read_text(encoding="utf-8").splitlines()[-30:]
        except (OSError, ValueError):
            found["progress"] = []
        found["change"] = how_far(self.notes)
        for part in ("wheel", "pedals", "rim"):   # the panel and the radio have no USB of their own
            found[part] = {"state": "being updated"}
            if not found["busy"]:
                try:
                    seen = self.looks.get(part, self.look)()
                    found[part] = {"state": seen.state, "program": seen.program, "version": seen.version, "build": seen.build}
                except installer.InstallError as exc:
                    found[part] = {"state": "problem", "problem": str(exc)}
            found[part]["unfinished"] = part in PARTS and (self.notes / PARTS[part]).exists()
        found["wheel"]["joins"] = False
        if not found["busy"]:
            with suppress(UpdateProblem):
                found["wheel"]["joins"] = self._next() != "wheel"   # would the panel and the radio be written too?
        found["pedals"]["problems"] = [problem] if (problem := find_stock(self.places, "pedals")[1]) else []
        found["screen"] = {"problems": [problem] if (problem := find_stock(self.places, "screen-pictures")[1]) else [],
                           "pictures": installer.pictures_written(self.notes / installer.SCREEN_NOTE)}
        return {**found, "problems": problems}

    def add_stock(self, path: Path) -> str:
        """Keep a copy of the owner's stock file where the app looks for it. Only the exact files are taken."""
        for name, load in ((installer.STOCK_FILE, installer.load_stock_file), (installer.PEDALS_FILE, installer.load_pedals_file)):
            try:
                load(path)
            except installer.InstallError:
                continue
            place = self.places[-1].with_name(name)
            place.parent.mkdir(parents=True, exist_ok=True)
            if path.resolve() != place.resolve():
                shutil.copyfile(path, place)
            return f"{name} is in place."
        with suppress(OSError):
            known = {wanted: name for name, wanted in installer.SCREEN_APPROVED.items()}
            if name := known.get(installer.fingerprint(path.read_bytes())):
                place = self.places[-1].with_name(name)
                place.parent.mkdir(parents=True, exist_ok=True)
                if path.resolve() != place.resolve():
                    shutil.copyfile(path, place)
                return f"{name} is in place."
        raise UpdateProblem(f"{path.name} isn't one of the stock files this app knows.")

    def _next(self) -> str:
        """Everything that can go on through the wheel's own cable. The radio and the panel only join while the wheel runs stock (EV-397)."""
        try:
            seen, note = self.look(), installer.Note.read(self.notes / PARTS["wheel"])
            if seen.state == installer.UPDATING:    # finish what was started
                return note.part if note and installer.chips_of(note.part) else "wheel"
            return "chips" if seen.program == installer.STOCK else "wheel"
        except installer.InstallError as exc:
            raise UpdateProblem(str(exc)) from exc

    def start(self, goal: str, part: str = "wheel") -> None:
        if part == "all":
            part = self._next()
        if goal not in GOALS or part not in PARTS and (part not in installer.SCREEN or goal != "ours"):
            raise UpdateProblem("The app can install OpenVelocity or put stock back, nothing else.")
        with self._lock:
            if self.busy:
                raise UpdateProblem("An update is already running.")
            self._package()
            stock, problem = find_stock(self.places, part)
            if not stock:
                raise UpdateProblem(problem)
            if not self._recorder():
                raise UpdateProblem("USBPcap isn't installed. Nothing was started.")
            assert self.firmware
            self.notes.mkdir(parents=True, exist_ok=True)
            for name in (installer.HOW_FAR, installer.PROGRESS):   # of the last time
                with suppress(OSError):
                    (self.notes / name).unlink(missing_ok=True)
            self._window = self._open([*self.way, goal, str(self.firmware.resolve()), "--stock", str(stock.resolve()),
                                       "--write", "--notes", str(self.notes.resolve()), "--part", part])
