"""Sets up BeamNG.drive for a wheel that runs our firmware. Touches the game's own files on this computer only.

BeamNG picks a ready-made setup by the wheel's USB number. It has one for the stock wheel and none for ours, so with our
firmware a player starts without binds and at half the force strength (EV-386). Our buttons and axes have the same numbers
as stock's, so the game's own file for the stock wheel fits. It is read from the player's copy of the game; none of it is
in this project. The result goes where the game keeps a player's own binds, and the old file is kept next to it.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
import json
import os
from pathlib import Path
import re
import subprocess

from .cable import NO_WINDOW
from .identity import TEST_ID

STOCK_MAP = "707710f5.json"                      # product, then vendor
OURS = "%04x%04x" % (TEST_ID[1], TEST_ID[0])
INSIDE = Path("steamapps/common/BeamNG.drive/settings/inputmaps")
KEPT = ".before-openvelocity"


class GameProblem(Exception):
    """A plain sentence for the person."""


def steam_libraries(steam: Path) -> Iterator[Path]:
    """Steam's own folder, and the other places it keeps games."""
    yield steam
    try:
        text = (steam / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    for path in re.findall(r'"path"\s+"([^"]+)"', text):
        yield Path(path.replace("\\\\", "\\"))


def steam_folder() -> Path | None:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except (ImportError, OSError):
        return None


def game_is_open() -> bool:
    try:
        listing = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace",
                                 timeout=30, check=True, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise GameProblem("Can't tell whether BeamNG is open, so nothing was changed.") from exc
    return "beamng.drive" in listing.lower()


def _is_button(bind: dict) -> bool:
    return not str(bind.get("control", "")).lower().endswith("axis")


def joined(stock: dict, mine: dict | None) -> dict:
    """The game's setup for the stock wheel under our number. Buttons the player bound stay theirs; axes come from the game,
    because a steering bind made by hand is what runs at half strength."""
    binds = stock.get("bindings")
    if not isinstance(binds, list) or not any(isinstance(b, dict) and b.get("action") == "steering" for b in binds):
        raise GameProblem("BeamNG's file for the stock wheel looks different than expected. Nothing was changed.")
    own = [b for b in (mine or {}).get("bindings") or [] if isinstance(b, dict) and _is_button(b)]
    taken = {str(b.get("control", "")).lower() for b in own}
    return {"bindings": [b for b in binds if str(b.get("control", "")).lower() not in taken] + own,
            "devicetype": stock.get("devicetype", "joystick"), "guid": "{%s-0000-0000-0000-504944564944}" % OURS.upper(),
            "name": "OpenVelocity wheel", "version": 1, "vidpid": OURS.upper()}


class BeamNG:
    def __init__(self, steam: Callable[[], Path | None] = steam_folder, local: Path | None = None,
                 is_open: Callable[[], bool] = game_is_open):
        self._steam, self._is_open = steam, is_open
        self._local = local or Path(os.environ.get("LOCALAPPDATA") or Path.home())

    def _stock_map(self) -> Path | None:
        steam = self._steam()
        found = (library / INSIDE / STOCK_MAP for library in steam_libraries(steam)) if steam else iter(())
        return next((path for path in found if path.is_file()), None)

    def _own_folder(self) -> Path:
        return self._local / "BeamNG" / "BeamNG.drive" / "current" / "settings" / "inputmaps"

    def _own_file(self) -> Path:
        return self._own_folder() / f"{OURS}.diff"

    def _mine(self) -> dict | None:
        """The player's own binds for our wheel, if there are any."""
        try:
            data = json.loads(self._own_file().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise GameProblem("Your binds for this wheel in BeamNG can't be read. Nothing was changed.") from exc
        return data if isinstance(data, dict) else None

    def state(self) -> dict:
        """Is the game here, and does it know our wheel?"""
        if not self._stock_map() or not self._own_folder().parent.is_dir():
            return {"found": False, "ready": False}
        try:
            binds = (self._mine() or {}).get("bindings") or []
        except GameProblem:
            binds = []
        # what a bind made by hand lacks
        ready = any(isinstance(b, dict) and b.get("action") == "steering" and (b.get("ffb") or {}).get("forceCoef") for b in binds)
        return {"found": True, "ready": ready}

    def set_up(self) -> str:
        source = self._stock_map()
        if not source:
            raise GameProblem("BeamNG wasn't found in Steam on this computer.")
        if not self._own_folder().parent.is_dir():
            raise GameProblem("Start BeamNG once and close it again, then try this again.")
        if self._is_open():
            raise GameProblem("Close BeamNG first. It would write over this.")
        try:
            stock = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GameProblem("BeamNG's file for the stock wheel can't be read. Nothing was changed.") from exc
        mine, target = self._mine(), self._own_file()
        text = json.dumps(joined(stock if isinstance(stock, dict) else {}, mine), indent=2)
        kept = target.with_name(target.name + KEPT)
        try:
            target.parent.mkdir(exist_ok=True)
            if mine is not None and not kept.exists():   # the first one is the player's own work
                kept.write_bytes(target.read_bytes())
            fresh = target.with_name(target.name + ".new")
            fresh.write_text(text, encoding="utf-8")
            fresh.replace(target)
        except OSError as exc:
            raise GameProblem(f"The setup couldn't be saved: {exc}") from exc
        return "BeamNG is set up. Start it and drive carefully at first: the force is about twice as strong as before."
