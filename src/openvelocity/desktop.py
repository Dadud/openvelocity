"""The app as a Windows program: a window of its own, without a browser, a server or an open port.

    OpenVelocity.exe                    the app
    OpenVelocity.exe --change ...       the app's helper that changes firmware, without a window. The app starts it as administrator (`updates.py`)

The pages are `companion_page.py`'s. They ask `Bridge` directly, inside this process. WebView2, a part of Windows, draws them
(decision 0017). Only `webview` and the message boxes need Windows; the rest is tested everywhere.
"""
from __future__ import annotations

import ctypes
import json
from pathlib import Path
import sys
import threading
import time
import traceback

from . import desktop_page
from .installer import HOW_FAR, PROGRESS
from .updates import UpdateProblem

NAME = "OpenVelocity"
BACK = "#12141a"
NO_WEBVIEW = ("This needs Microsoft's WebView2, which Windows 11 has built in. Here it is missing.\n\nGet the \"Evergreen Runtime\" from "
              "developer.microsoft.com/microsoft-edge/webview2 and start this again.")


def message(text: str, ask: bool = False) -> bool:
    """A plain Windows box. True for OK or Yes."""
    if sys.platform != "win32":
        print(text, file=sys.stderr)
        return True
    style = 0x4 | 0x30 | 0x100 if ask else 0x30   # Yes and No with No first, or OK, and a warning sign
    return ctypes.windll.user32.MessageBoxW(None, text, NAME, style | 0x10000) in (1, 6)


class Bridge:
    """What the pages may ask for. pywebview offers every public name to them, so there are only these."""

    def __init__(self, app) -> None:
        self._app, self._window, self._dirty, self._asked = app, None, False, 0

    def call(self, path: str, body: str | None = None) -> dict:
        """The same questions and answers as in the browser version, without the web in between."""
        if not isinstance(path, str) or not path.startswith("/api/"):
            return {"status": 404, "body": {"error": "not found"}}
        self._asked += 1
        status, _, data = self._app.handle(path) if body is None else self._app.post(path, str(body).encode())
        return {"status": status, "body": json.loads(data)}

    def unsaved(self, yes: bool) -> None:
        self._dirty = bool(yes)

    def save_file(self, name: str, text: str) -> str:
        """Ask where, and write it there. Returns what to tell the person."""
        from webview import FileDialog

        chosen = self._window.create_file_dialog(FileDialog.SAVE, save_filename=Path(str(name)).name)
        if not chosen:
            return ""
        path = Path(chosen if isinstance(chosen, str) else chosen[0])
        try:
            path.write_text(str(text), encoding="utf-8")
        except OSError as exc:
            return f"Not saved: {exc.strerror}"
        return f"Saved as {path.name}."

    def choose_stock(self) -> str:
        """Ask for the owner's stock files and keep copies where the app looks for them."""
        from webview import FileDialog

        chosen = self._window.create_file_dialog(FileDialog.OPEN, allow_multiple=True, file_types=("Firmware (*.bin)",))
        return " ".join(self._add(Path(path)) for path in chosen or ())

    def _add(self, path: Path) -> str:
        try:
            return self._app.updates.add_stock(path)
        except (UpdateProblem, OSError) as exc:
            return str(exc)

    def _may_close(self) -> bool:
        if self._app.updates and self._app.updates.busy:
            message("The firmware is being written. This window can close when it's done. Leave the cables in.")
            return False
        return not self._dirty or message("The settings have changes that aren't saved to the wheel. Close anyway?", ask=True)


class Pressed:
    """Stands where the keyboard of a command window would be. The person already said yes: the app starts this after the button under the
    warning (`companion_page.py`), for the one goal and part that are on the command line."""

    def __init__(self, notes: Path | None = None) -> None:
        self._notes, self._link = notes, None

    def _say(self, text: str) -> None:
        """The app's page reads it from the notes (`real_link.told`)."""

    def _ask(self, question: str) -> str:
        return question.split('"')[1]

    def _watch(self, link) -> None:
        self._link = link

    def _far(self, code: int | None = None) -> None:
        """For the app's page. Must never stop an update."""
        gate = getattr(self._link, "gate", None)
        if self._notes:
            try:
                (self._notes / HOW_FAR).write_text(json.dumps({"part": gate.next / len(gate.plan) if gate else 0.0, "code": code}), encoding="utf-8")
            except OSError:
                pass


def _show(html: str, api, size: tuple[int, int], title: str, check: Path | None, ready) -> None:
    """One window, until it is closed."""
    import webview
    from webview.platforms import winforms

    if not winforms.is_chromium:
        message(NO_WEBVIEW)
        raise SystemExit(1)
    webview.settings["ALLOW_FILE_URLS"] = False
    window = webview.create_window(title, html=html, js_api=api, width=size[0], height=size[1], min_size=(640, 480),
                                   background_color=BACK, text_select=True)
    api._window = window
    window.events.closing += api._may_close
    window.events.shown += lambda: dark_title(title)

    def look() -> None:
        """For the automatic check: is the page alive? Says so in a file, and closes."""
        end = time.monotonic() + 40
        while not ready() and time.monotonic() < end:
            time.sleep(0.2)
        told = {}
        for page in ("live", "settings", "firmware"):
            window.evaluate_js(f"show('{page}')")
            time.sleep(3)   # for the answers, and for a picture from outside
            told[page] = window.evaluate_js(f"told('{page}')")
        told["ready"] = bool(ready())
        check.write_text(json.dumps(told), encoding="utf-8")
        window.destroy()

    webview.start(look if check else None, gui="edgechromium")


def dark_title(title: str) -> None:
    """The title bar like the rest, also where Windows is set to light."""
    user = ctypes.windll.user32
    user.FindWindowW.restype = ctypes.c_void_p
    if found := user.FindWindowW(None, title):
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(found), 20, ctypes.byref(ctypes.c_int(1)), 4)


def only_one() -> bool:
    """False if the app already runs. Then its window comes to the front."""
    kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.windll.user32
    kernel.CreateMutexW.restype = ctypes.c_void_p
    only_one.held = kernel.CreateMutexW(None, False, "OpenVelocityApp")  # type: ignore[attr-defined]  # as long as we run
    if ctypes.get_last_error() != 183:
        return True
    user.FindWindowW.restype = ctypes.c_void_p
    if found := user.FindWindowW(None, NAME):
        user.ShowWindow(ctypes.c_void_p(found), 9)
        user.SetForegroundWindow(ctypes.c_void_p(found))
    return False


def app(home: Path, check: Path | None) -> int:
    from .cli import connect

    if not only_one():
        return 0
    made, follower = connect(home, way=("--change",))
    bridge = Bridge(made)
    follower.start()
    try:
        _show(desktop_page.app_html(), bridge, (1080, 800), NAME, check, lambda: bridge._asked > 3)
    finally:
        follower.stop()
    return 0


def change(argv: list[str]) -> int:
    """The app's helper: changes firmware, as administrator and without a window. The app shows how far it is."""
    from . import real_link

    notes = Path(argv[argv.index("--notes") + 1]) if "--notes" in argv[:-1] else None
    person, done = Pressed(notes), [1]

    def work() -> None:
        try:
            done[0] = real_link.main(argv, person)
        except SystemExit:   # argparse
            pass
        except Exception as exc:   # noqa: BLE001  the person has to see it
            keep_error()
            if notes:
                try:
                    with open(notes / PROGRESS, "a", encoding="utf-8") as fh:
                        fh.write(f"STOPPED: {type(exc).__name__}. If an update had started, leave the wheel on and run the same again.\n")
                except OSError:
                    pass

    worker = threading.Thread(target=work)
    worker.start()
    while worker.is_alive():
        person._far()
        worker.join(0.5)
    person._far(done[0])
    return done[0]


def home_folder() -> Path:
    """Where the program is. From a checkout: the working folder."""
    program = Path(sys.executable)
    return program.parent if program.stem.lower() == NAME.lower() else Path.cwd()


def keep_error() -> Path | None:
    try:
        folder = home_folder() / "notes"
        folder.mkdir(exist_ok=True)
        path = folder / "error.txt"
        path.write_text(traceback.format_exc(), encoding="utf-8")
        return path
    except OSError:
        return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    check = None
    if argv[:1] == ["--check"]:
        check, argv = Path(argv[1]), argv[2:]
    try:
        return change(argv[1:]) if argv[:1] == ["--change"] else app(home_folder(), check)
    except Exception as exc:   # noqa: BLE001  there is no command window to show it in
        path = keep_error()
        message(f"OpenVelocity can't start: {exc}" + (f"\n\nMore is in {path.parent.name}\\{path.name}." if path else ""))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
