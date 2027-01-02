"""Put our main program on a wheel, and put stock back. This file reaches a simulated wheel only.

The connection to a real one is real_link.py (decision 0012). For that one, only the exact files in APPROVED will do.

    python -m openvelocity.installer OUR_MAIN.bin [--archive DIR] [--fault cut|lost] [--forgets]

plays an install and a return to stock, with a fault in the middle of each if asked.

How it stays safe:
- Nothing starts without a checked copy of the wheel's own stock version, the way back.
- The main chip is written, and the radio and panel only when asked for. The motor's packets are refused twice.
- A note on disk says what was going on, so a power cut or a computer crash can be picked up.
- Settings are saved on this computer before our firmware is replaced, and put back when it returns.
- When a reply is missing it never sends "finish". It starts over from the erase, because a block
  can't be sent twice.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Callable, Iterable, Protocol

from . import config, fwpatch, identity, inventory, screen_update, settings
from .updater_sim import (BLOCK_DATA, ENTER_BOOT_PACKET, FINISH_PACKET, MAIN, PANEL, RADIO, SLOTS, BootDevice, Loader, PackageError, SimulationError,
                          StockPackage, boot_packet_block, boot_packet_erase, check_packets, safe_plan, with_main, with_panel, with_radio)


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


SCREEN = {"screen-pictures": "pictures", "screen-pages": "pages"}   # what a run may ask for, and the step in screen_update.py
SCREEN_FILE, SCREEN_NOTE = "14ShowFile.bin", "screen.json"
SCREEN_APPROVED = {   # the stock Tuner's, as it wrote them to the owner's screen (EV-396)
    SCREEN_FILE: "1cfc1140168b93c68cf4715dbdd75f2a6356c84b0745d70b006916c70e0ed717",
    "22_Config.bin": "3011eca08550f2bba9ff84eed5325179ee57d613a595b1b336805bd8566db5b6",
}
STOCK_FILE = "VelocityOneTuner_Firmware.bin"
PEDALS_FILE = "VelocityOneTuner_Pedals_Firmware.bin"
STOCK_VERSION = "1.92"
"""The only stock version our program was compared with. The other chips keep it, so it has to match."""
START, OUR_END = 0x08010000, 0x20000
TRIES = 3
PROGRESS = "progress.txt"  # what the tool said, beside the note, for the app's page
HOW_FAR = "running.json"   # how far it is, while the app's own helper runs, and how it ended
APPROVED = {
    "stock": "3dc2ae502e611257203f6c13a11a6d032b9581b9df350a6875192c76d9f33d21",     # the base file of 1.92
    "ours": "dd0e1bf413da05d2b7b99cfcb32b265c674424a8c6003f5df988d2cd3e041b4e",      # docs/install-guide.md
    "marked": "51c16fc575e2a17ccffdf29d832771d7054d9d0e25cadfdfd588026fa2359223",    # stock with MARK, made from the owner's copy each time
}
PEDALS_APPROVED = {
    "stock": "26bc12bbfe51f23363ade93980f3ac833256b680039b5da7eeb90fe078dc76e5",     # the pedals file of 1.04
    "ours": "40ad8fdb791e1d5f43d6aa17cc95becfe5ef7b3f860631c152f171b73eb1669c",      # docs/firmware/own-pedals.md
}
PANEL_APPROVED = "cacb54d6657af61220c38a59c48e1f230eea475e140269b80a1d1cf2c4558a0e"     # ours, docs/every-chip.md
RADIO_APPROVED = "201c6c173a4f351f247c8fa1641936e3839ee766e6ceab7787f6e7cb02445f2a"     # ours, docs/firmware/own-radio.md
"""The only files that may go to a real wheel. A new build needs its rehearsal, and then a new line here."""

STOCK, OURS, UNKNOWN = "stock", "OpenVelocity", "something unknown"
MARKED = "stock that shows V9.92"
MARK = fwpatch.Patch(
    "version-mark", "the dash shows V9.92 instead of V1.92", APPROVED["stock"], 4,
    (fwpatch.Edit(0x08026AB0, bytes.fromhex("3920"), fingerprint(bytes.fromhex("3120")),
                  "the first figure of the version text on the dash (EV-345)"),))
"""The smallest change that can be seen: does the wheel start a main program that isn't the maker's, byte for byte?
Over USB it still says 1.92, so this tool and the stock Tuner keep treating it as stock."""
RUNNING, UPDATING, SILENT, GONE = "running", "update mode", "not answering", "not connected"


class InstallError(RuntimeError):
    """Nothing more was done. The message says what to do next and is safe to show."""


@dataclass(frozen=True)
class Seen:
    """What the wheel says about itself. In update mode it can't say what it is."""

    state: str
    program: str = UNKNOWN
    version: str = ""       # the stock version, for ours the one it was made to go with
    build: str = ""         # what our program calls itself


class Link(Protocol):
    """All the installer needs from a wheel."""

    simulated: bool

    def look(self) -> Seen: ...

    def enter(self) -> None: ...

    def send(self, packet: bytes) -> bool:
        """True if the wheel answered. Raises ConnectionError when it is gone."""
        ...

    def settings(self) -> bytes | None:
        """Our program's 112 bytes. Only asked of a wheel that runs it. None if it doesn't say."""
        ...

    def set_settings(self, data: bytes) -> bool: ...

    def arm(self, plan: list[bytes]) -> None:
        """What is going to be sent. A real connection lets nothing else through."""
        ...


# -- the two programs -----------------------------------------------------------------------


def load_stock(archive: str | Path) -> StockPackage:
    """The stock package from the private archive, if it is exactly the file it should be."""
    path = Path(archive) / inventory.FIRMWARE_DIRNAME / STOCK_FILE
    try:
        wanted = inventory.load_manifest(archive)[0].get(STOCK_FILE)
        data = path.read_bytes()
        version = (path.parent / "VelocityOneTuner_Firmware_Version.bin").read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise InstallError(f"No usable copy of the stock firmware, so there would be no way back: {exc}") from exc
    if not wanted or hashlib.sha256(data).hexdigest() != wanted["sha256"]:
        raise InstallError("The copy of the stock firmware is damaged or isn't the one on record. Nothing was started.")
    if version not in (STOCK_VERSION, STOCK_VERSION.replace(".", "")):
        raise InstallError(f"The stock copy is version {version}, but only {STOCK_VERSION} is supported.")
    return StockPackage(data)


def load_stock_file(path: Path) -> StockPackage:
    """The stock file by itself, without the archive's list. It has to be the approved one, byte for byte."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InstallError(f"No usable copy of the stock firmware, so there would be no way back: {exc.strerror}") from exc
    if fingerprint(data) != APPROVED["stock"]:
        raise InstallError(f"{path.name} isn't the stock firmware {STOCK_VERSION}, or it is damaged. Nothing was started.")
    return StockPackage(data)


def load_screen_files(path: Path) -> tuple[bytes, bytes]:
    """The owner's page file and, next to it, the screen's start-up file. Our pages are put into a copy of the first."""
    found = []
    for name, wanted in SCREEN_APPROVED.items():
        try:
            data = path.with_name(name).read_bytes()
        except OSError as exc:
            raise InstallError(f"Your copy of {name}, a stock screen file, isn't here: {exc.strerror}") from exc
        if fingerprint(data) != wanted:
            raise InstallError(f"{name} isn't the stock screen file this tool knows, or it is damaged. Nothing was started.")
        found.append(data)
    return found[0], found[1]


def pictures_written(note: Path) -> bool:
    """Whether step one of the screen was finished with the pictures that belong to these pages."""
    try:
        return json.loads(note.read_text(encoding="utf-8"))["pictures"] == screen_update.APPROVED["pictures"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def check_program(program: bytes) -> bytes:
    """Our main program, if it is whole. The same sum openfw/main/recovery.c works out at every start."""
    if len(program) % 4 or not 0x400 <= len(program) <= OUR_END:
        raise InstallError("This isn't an OpenVelocity main program: the size is wrong.")
    words = [int.from_bytes(program[i:i + 4], "little") for i in range(0, len(program), 4)]
    total = 0x811C9DC5
    for word in words[:-1]:
        total = (total ^ word) * 0x01000193 & 0xFFFFFFFF
    if total != words[-1]:
        raise InstallError("This OpenVelocity program is damaged, or isn't one. Build or download it again.")
    if not 0x20000000 < words[0] <= 0x20010000 or not words[1] & 1 or not START < words[1] < START + len(program):
        raise InstallError("This program wasn't made for the wheel's main chip.")
    return program


def build_name(program: bytes) -> str:
    """What this program will call itself over USB, or "" if it holds no such text."""
    at = program.find(bytes([identity.REPORT_ID]) + identity.NAME.encode())
    try:
        return str(identity.decode(program[at:at + identity.SIZE])) if at >= 0 else ""
    except identity.NotOurs:
        return ""


# -- the note on disk -----------------------------------------------------------------------


def _keep(path: Path, data: object) -> None:
    """Write a file so that a crash leaves the old one or the new one, never half of one."""
    fresh = path.with_name(path.name + ".new")
    with open(fresh, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(fresh, path)


@dataclass(frozen=True)
class Note:
    """What was going on. Written before the wheel is touched, removed when all is well."""

    goal: str
    stock: str    # fingerprints
    program: str
    complete: bool = False   # everything was sent and answered, only the restart was left
    part: str = "main"       # which installer it was

    def write(self, path: Path) -> None:
        _keep(path, asdict(self))

    @staticmethod
    def read(path: Path) -> "Note | None":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            note = Note(**data)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, TypeError) as exc:
            raise InstallError("The note about the last update can't be read. "
                               "If the wheel is in update mode, put stock back with the stock Tuner.") from exc
        if (note.goal not in (STOCK, OURS, MARKED) or not isinstance(note.stock, str) or not isinstance(note.program, str)
                or not isinstance(note.complete, bool) or not isinstance(note.part, str)):
            raise InstallError("The note about the last update makes no sense. "
                               "If the wheel is in update mode, put stock back with the stock Tuner.")
        return note


# -- the work ---------------------------------------------------------------------------------


# EV-324, EV-325, EV-349: seen with stock and with our program on it, both fine. Menu opens the form for an Xbox.
STUCK = ("The wheel doesn't start. Close the stock Tuner. Unplug the power adapter and USB and wait 30 seconds. Hold only View "
         "(two squares, not Menu), plug in the adapter, then USB, and hold it 5 more seconds. That opens update mode on a wheel "
         "that starts; nobody has tried it on a damaged one. "
         "If update mode comes up, run this again. If not, the wheel has to be opened. "
         "To leave update mode without an update, unplug both the power adapter and USB, and wait before you plug them in again.")


# The stock Tuner never waits for an answer (EV-148), so it may work where this tool can't.
NO_ANSWERS = ("The wheel never answered, so this tool can't tell whether anything arrives, and stopped. The old program may "
              "already be erased. Don't try again with this tool: put stock back with the stock Tuner, which doesn't wait "
              "for answers. The wheel stays in update mode until then.")


class Installer:
    thing, chip = "wheel", "main"
    stock_version = STOCK_VERSION
    warning = ("This erases the wheel's main program and writes {goal}. It can cost the wheel: there is no backup of its chips.\n"
               "Leave the adapter and USB plugged in until it says Done.")
    stuck, no_answers, revive = STUCK, NO_ANSWERS, "Switch it off and on"
    look_at = {STOCK: "", OURS: "", MARKED: ""}   # what only a person can see
    one_chip = False   # then what runs on the others can't matter, and an unknown update mode is no reason to stop
    nowhere = ("No wheel found. Connect it and switch it on. If its lights blink yellow, it may be in update mode for "
               "an Xbox: unplug both cables for 30 seconds and hold only View, not Menu, while you plug them in.")

    def __init__(self, link: Link, stock: StockPackage, program: bytes, note: Path,
                 say: Callable[[str], None] = lambda text: None):
        files = {"stock": stock.data, "ours": program}
        if fingerprint(stock.data) == MARK.stock_sha256:
            files["marked"] = fwpatch.apply_patch(stock.data, MARK)[0]
        if not link.simulated and {name: fingerprint(data) for name, data in files.items()} != APPROVED:
            raise InstallError("This isn't the stock file or the build that was approved for a real wheel.")
        self.link, self.stock, self.program, self.path = link, stock, check_program(program), note
        self.backup = note.with_name("settings.json")
        self.said: list[str] = []
        self.answered = False      # has the wheel answered anything in update mode?
        self._tell = say
        self.packages = {STOCK: stock, OURS: with_main(stock, program)}
        if "marked" in files:
            self.packages[MARKED] = StockPackage(files["marked"])
        # Every direction is planned, and so checked, before either may start.
        self.plans = {goal: safe_plan(package, stock, (MAIN,)) for goal, package in self.packages.items()}

    def say(self, text: str) -> None:
        self.said.append(text)
        self._tell(text)

    def inspect(self) -> dict:
        """What is known, and what an install would do. Changes nothing."""
        seen = self.link.look()
        try:
            note = Note.read(self.path)
            unfinished = asdict(note) if note else None
        except InstallError as exc:
            unfinished = {"problem": str(exc)}
        return {
            "wheel": asdict(seen),
            "stock copy": {"version": self.stock_version, "sha256": fingerprint(self.stock.data)},
            "our program": {"build": build_name(self.program) or "doesn't say", "bytes": len(self.program),
                            "sha256": fingerprint(self.program)},
            "would send": {goal: {"messages": len(plan), "chips": [self.chip]} for goal, plan in self.plans.items()},
            "unfinished update": unfinished,
            "settings saved here": self.backup.exists(),
        }

    def report(self, path: Path) -> None:
        """Everything someone else needs to help. No serial numbers, and no folder names."""
        _keep(path, {"kind": "OpenVelocity installer report", "simulated": self.link.simulated,
                     **self.inspect(), "what happened": [_masked(text, self.path) for text in self.said]})

    def install(self) -> None:
        self._change(OURS)

    def restore(self, again: bool = False) -> None:
        """`again` writes stock also over stock, which tries this tool with the bytes the wheel already has."""
        self._change(STOCK, again)

    def mark(self) -> None:
        """Stock with one figure changed. The way back is `restore(again=True)`: the wheel can't tell the two apart."""
        if MARKED not in self.plans:
            raise InstallError("The changed stock program can only be made from the stock file it was written for.")
        self._change(MARKED, True)

    def unfinished(self) -> str | None:
        """What an earlier run was doing, if the wheel is still in the middle of it."""
        note = Note.read(self.path)
        return note.goal if note and self.link.look().state != RUNNING else None

    def _note(self, goal: str, complete: bool = False) -> Note:
        return Note(goal, fingerprint(self.stock.data), fingerprint(self.program), complete, self.chip)

    def _save_settings(self) -> None:
        data = self.link.settings()
        if data is None and not self.link.simulated:
            return   # a real wheel isn't asked here. Its settings stay in a part of the memory that no update touches
        try:
            if data is None:
                raise settings.SettingsError("the wheel doesn't give them")
            _keep(self.backup, settings.to_dict(settings.decode(data)))
            self.say("Saved the wheel's settings on this computer.")
        except (settings.SettingsError, OSError) as exc:  # must not stand in the way of going back to stock
            self.say(f"The wheel's settings could not be saved: {exc}")

    def _return_settings(self) -> None:
        """The wheel keeps its settings outside the program, so usually there is nothing to do."""
        try:
            wanted = settings.from_dict(json.loads(self.backup.read_text(encoding="utf-8"))).encode()
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:  # SettingsError is a ValueError
            self.say(f"The saved settings can't be used, so the wheel keeps its own: {exc}")
            return
        if self.link.settings() == wanted:
            self.say("The wheel kept its settings.")
        elif self.link.set_settings(wanted) and self.link.settings() == wanted:
            self.say("Put the saved settings back.")
        else:
            self.say(f"The wheel didn't take the saved settings. They are still in {self.backup.name}.")

    def _ready(self, goal: str) -> bool:
        """Check that this wheel may be changed. False if there is nothing to do."""
        seen = self.link.look()
        if seen.state == GONE:
            raise InstallError(self.nowhere + (f" If it is on: {self.stuck}" if self.path.exists() else ""))
        if seen.state == SILENT:
            raise InstallError(self.stuck)
        if seen.state == UPDATING:
            note = Note.read(self.path)
            if note is None and self.one_chip:
                self.say("Already in update mode.")
                return True
            if note is None:
                raise InstallError(f"The {self.thing} is in update mode, but not because of this program, so its version "
                                   "is unknown. Put stock back with the stock Tuner first.")
            if note.stock != fingerprint(self.stock.data):
                raise InstallError("The last update used another stock version. Use that one again.")
            left = [name for name in chips_of(note.part) if name not in chips_of(self.chip)]
            if left:  # never a reason to stop: this may be the way out
                self.say(f"The last update was for the {' and '.join(left)} and didn't finish. Afterwards, write the {' and '.join(left)} again.")
            self.say("Picking up an unfinished update.")
            return True
        if seen.program == UNKNOWN or seen.version != self.stock_version:
            raise InstallError(f"This {self.thing} runs {seen.program} {seen.version}".rstrip()
                               + f". Only stock {self.stock_version} and OpenVelocity are supported.")
        return not (seen.program == goal == STOCK)

    def _shows(self, goal: str) -> str:
        """What the wheel calls itself after this."""
        return STOCK if goal == MARKED else goal

    def _change(self, goal: str, again: bool = False) -> None:
        if not self._ready(goal) and not again:
            self.say(f"The {self.thing} already runs stock.")
            self.path.unlink(missing_ok=True)
            return
        seen = self.link.look()
        if seen.state == RUNNING and seen.program == self._shows(goal) and Note.read(self.path) == self._note(goal, True):
            self._check(goal, seen)  # last time only the restart was missing
            return
        try:
            self._note(goal).write(self.path)
        except OSError as exc:
            raise InstallError(f"Can't keep notes on this computer, so nothing was started: {exc}") from exc
        try:
            self.link.arm(self.plans[goal])
            if seen.state != UPDATING:
                if seen.program == OURS:
                    self._save_settings()
                self.say("Entering update mode.")
                self.link.enter()
                if self.link.look().state != UPDATING:
                    raise InstallError(f"The {self.thing} didn't enter update mode. Nothing was changed.")
            for attempt in range(1, TRIES + 1):
                self.say(f"Writing {goal}, try {attempt}. Leave the {self.thing} on.")
                if self._write(self.plans[goal]):
                    break
                self.say(f"The {self.thing} missed a message. Starting the write over.")
            else:
                if not self.answered:
                    raise InstallError(self.no_answers)
                raise InstallError(f"The {self.thing} keeps missing messages. It is still in update mode and safe. "
                                   "Try another cable or USB port, then run this again.")
        except ConnectionError as exc:
            raise InstallError(f"The {self.thing} went away in the middle of the update. {self.revive}, then run this again.") from exc
        self._finish(goal)

    def _write(self, packets: list[bytes]) -> bool:
        """Everything but the finish. False if a reply was missing."""
        check_packets(packets)
        assert packets[-1] == FINISH_PACKET and FINISH_PACKET not in packets[:-1]
        for packet in packets[:-1]:
            if not self.link.send(packet):
                return False
            self.answered = True
        return True

    def _finish(self, goal: str) -> None:
        try:
            self._note(goal, True).write(self.path)
        except OSError as exc:
            raise InstallError(f"Can't keep notes on this computer. The {self.thing} is still in update mode and safe: {exc}") from exc
        try:
            self.link.send(FINISH_PACKET)  # the wheel restarts, so no answer means nothing here
        except ConnectionError:
            pass
        seen = self.link.look()
        if seen.state == RUNNING and seen.program == self._shows(goal):
            self._check(goal, seen)
        elif seen.state == SILENT:
            raise InstallError(self.stuck)
        elif seen.state == RUNNING:
            raise InstallError(f"The {self.thing} started, but runs {seen.program}. Run this again.")
        else:
            raise InstallError(f"The {self.thing} hasn't come back yet. {self.revive}, then run this again.")


    def _check(self, goal: str, seen: Seen) -> None:
        """Is it the program that was sent? Nothing can read the wheel's memory back, but ours checks its own
        sum at every start (openfw/main/recovery.c), so running at all means it is whole."""
        wanted = build_name(self.program) if self._shows(goal) == OURS else ""
        if wanted and seen.build != wanted:
            self.path.unlink(missing_ok=True)  # or the next run would believe the note again
            raise InstallError(f"The {self.thing} runs {seen.build or 'another build'} instead of {wanted}. Run this again.")
        if self._shows(goal) == OURS:
            self._return_settings()
        self.path.unlink(missing_ok=True)
        self.say(f"Done. The {self.thing} runs {seen.build or goal}.{self.look_at[goal]}")


class ChipsInstaller(Installer):
    """The control panel's and the radio's programs, through the wheel's own update mode. The main chip gets our program after
    them, as in every update the wheel has seen: nobody knows what its loader does when only another chip is named.

    Only from stock, which is how the stock Tuner does it. From our main program the real wheel refused the radio's erase twice (EV-397)."""

    no_answers = ("The wheel never answered, so this tool can't tell whether anything arrives, and stopped. Some old programs may "
                  "already be erased. Don't try again: put stock back with the stock Tuner, which writes every chip.")

    def __init__(self, link: Link, stock: StockPackage, program: bytes, note: Path, say: Callable[[str], None] = lambda text: None,
                 *, chips: dict[str, bytes]):
        super().__init__(link, stock, program, note, say)
        if not chips or set(chips) - set(CHIPS):
            raise InstallError("Only the panel and the radio can be written together with the main chip.")
        whole = ours = self.packages[OURS]
        for name, data in chips.items():
            if not link.simulated and fingerprint(data) != CHIPS[name].approved():
                raise InstallError(f"This isn't the {name} program that was approved for a real wheel.")
            whole = CHIPS[name].put(whole, CHIPS[name].check(data))
        self.chip = part_of(chips)
        names = " and ".join(name for name in CHIPS if name in chips)
        self.warning = (f"This erases the programs of the {names} and writes {{goal}} there, and then writes our main program. It can cost "
                        "the wheel: there is no backup of its chips.\nLeave the adapter and USB plugged in until it says Done.")
        self.look_at = {OURS: " Switch it off and on." + "".join(CHIPS[n].look_at for n in CHIPS if n in chips),
                        STOCK: f" The {names} should have stock again. Try the buttons."}
        self.packages = {STOCK: ours, OURS: whole}
        tags = [CHIPS[name].tag for name in CHIPS if name in chips] + [MAIN]
        self.plans = {goal: safe_plan(package, stock, tags) for goal, package in self.packages.items()}

    def _shows(self, goal: str) -> str:
        return OURS

    def _ready(self, goal: str) -> bool:
        super()._ready(goal)
        seen = self.link.look()
        if seen.state == RUNNING and seen.program != STOCK:
            raise InstallError("The panel and radio can only be written while the wheel runs stock. Put stock back on the wheel first. Nothing was sent.")
        return True


def check_panel(program: bytes) -> bytes:
    """Could this be the panel's program? It carries no name and no sum, so the fingerprint is what counts."""
    stack, start = (int.from_bytes(program[at:at + 4], "little") for at in (0, 4))
    if not 0x200 <= len(program) <= SLOTS[PANEL] or not 0x20000000 < stack <= 0x20010000 or not START < start < START + len(program):
        raise InstallError("This isn't a program for the control panel.")
    return program


def check_radio(program: bytes) -> bytes:
    """Could this be the radio's program? It starts at 0 with a RISC-V jump, as stock's does. The fingerprint is what counts."""
    if not 0x200 <= len(program) <= SLOTS[RADIO] or program[0] & 0x7F != 0x6F:
        raise InstallError("This isn't a program for the radio.")
    return program


@dataclass(frozen=True)
class OtherChip:
    tag: int
    check: Callable[[bytes], bytes]
    put: Callable[[StockPackage, bytes], StockPackage]
    approved: Callable[[], str]
    look_at: str


CHIPS = {  # in the order the stock Tuner writes them. Never the motor
    "radio": OtherChip(RADIO, check_radio, with_radio, lambda: RADIO_APPROVED,
                       " If the rim's buttons do nothing after half a minute, put stock back on the radio."),
    "panel": OtherChip(PANEL, check_panel, with_panel, lambda: PANEL_APPROVED,
                       " The panel's lights are green for a second if our panel program runs. Then try its buttons."),
}


def part_of(chips: Iterable[str]) -> str:
    """What a run is called on the command line and in its note."""
    return "chips" if set(chips) == set(CHIPS) else next(iter(chips))


def chips_of(part: str) -> tuple[str, ...]:
    return tuple(CHIPS) if part == "chips" else (part,) if part in CHIPS else ()


def pedals_plan(program: bytes) -> list[bytes]:
    """The same messages as for the main chip, but for the loader in the pedals, which has one chip only."""
    blocks = (program[at:at + BLOCK_DATA] for at in range(0, len(program), BLOCK_DATA))
    return [boot_packet_erase(MAIN), *(boot_packet_block(MAIN, i, data) for i, data in enumerate(blocks)), FINISH_PACKET]


class PedalsInstaller(Installer):
    """The pedals on their own USB plug. Their loader is in the owner's stock file, so this is rehearsed with the maker's own."""

    thing, chip, revive, one_chip = "pedal set", "pedals", "Unplug it and plug it in", True
    stock_version = "1.04"
    warning = ("This erases the pedals' program and writes {goal}. It can cost the pedals: there is no backup of their chip.\n"
               "Leave them plugged in until it says Done. That matters most for stock: at its first start the maker's program "
               "rewrites the pedals' loader, and pedals unplugged at that moment would stay dead.")
    nowhere = "No pedals found. Plug their own USB cable into this computer, not into the wheel."
    stuck = ("The pedals don't start. Unplug them, wait 10 seconds and plug them into this computer again. Our program goes back to "
             "update mode by itself if this computer can't reach it for a minute. Then run this again.")
    no_answers = ("The pedals never answered, so this tool can't tell whether anything arrives, and stopped. Their old program may "
                  "already be erased. They stay in update mode. Put stock back with the stock Tuner, which doesn't wait for answers.")

    def __init__(self, link: Link, stock: bytes, program: bytes, note: Path, say: Callable[[str], None] = lambda text: None):
        if fingerprint(stock) != PEDALS_APPROVED["stock"] or not link.simulated and fingerprint(program) != PEDALS_APPROVED["ours"]:
            raise InstallError("This isn't the stock pedals file or the build that was approved for real pedals.")
        self.link, self.program, self.path = link, check_program(program), note
        self.stock = PedalsStock(stock)  # type: ignore[assignment]
        name = bytes([identity.REPORT_ID]) + identity.NAME.encode() + bytes([identity.FORMAT, identity.PEDALS])
        if name not in program or not build_name(program):
            raise InstallError("This program wasn't made for the pedals.")
        self.backup = note.with_name("no-settings")
        self.said, self.answered, self._tell = [], False, say
        self.plans = {STOCK: pedals_plan(stock), OURS: pedals_plan(program)}

    def _save_settings(self) -> None:
        """Both programs keep the pedals' settings in the same place, outside the program."""

    def _return_settings(self) -> None:
        pass


@dataclass(frozen=True)
class PedalsStock:
    data: bytes


def load_pedals_file(path: Path) -> bytes:
    """The owner's stock pedals file, byte for byte the approved one."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InstallError(f"No usable copy of the stock pedals firmware, so there would be no way back: {exc.strerror}") from exc
    if fingerprint(data) != PEDALS_APPROVED["stock"]:
        raise InstallError(f"{path.name} isn't the stock pedals firmware {PedalsInstaller.stock_version}, or it is damaged. "
                           "Nothing was started.")
    return data


def _masked(text: str, note: Path) -> str:
    """Folder names often hold a person's name."""
    # longest first, or a folder inside the home folder would lose only its beginning
    for folder in sorted({str(note.parent), str(note.parent.resolve()), str(Path.home())}, key=len, reverse=True):
        for shape in (folder, folder.replace("\\", "\\\\")):  # error texts double the backslashes
            text = text.replace(shape, "(folder)") if len(folder) > 3 else text
    return text


# -- the simulated wheel ----------------------------------------------------------------------


class SimulatedLink:
    """The update model behind the installer's link, with faults on request."""

    simulated = True

    def __init__(self, device: BootDevice, programs: dict[str, bytes], version: str = STOCK_VERSION):
        self.device, self.version = device, version
        self.programs = {name: data.ljust(SLOTS[MAIN], b"\xff") for name, data in programs.items()}
        self.sent: list[bytes] = []
        self.cut_at: int | None = None     # the power goes while this packet is handled
        self.kept = settings.Settings().encode()
        self.lose: set[int] = set()        # these never arrive
        self.lose_reply: set[int] = set()  # these arrive, but the answer doesn't

    def look(self) -> Seen:
        if not self.device.connected:
            return Seen(GONE)
        if self.device.state != "normal":
            return Seen(UPDATING if self.device.state == "boot" else SILENT)
        now = self.device.flash[MAIN]
        name = next((n for n, data in self.programs.items() if data == now), UNKNOWN)
        return Seen(RUNNING, name, self.version, build_name(bytes(now)) if name == OURS else "")

    def enter(self) -> None:
        self.device.unlock_armed = True
        self.device.feed(ENTER_BOOT_PACKET)

    def send(self, packet: bytes) -> bool:
        number = len(self.sent)
        self.sent.append(packet)
        if number == self.cut_at:
            self.device.cut_during(packet)
            self.device.connected = False
            raise ConnectionError("simulated power cut")
        if number in self.lose:
            return False
        return self.device.feed(packet) is not None and number not in self.lose_reply

    def settings(self) -> bytes | None:
        return self.kept

    def set_settings(self, data: bytes) -> bool:
        self.kept = data
        return True

    def arm(self, plan: list[bytes]) -> None:
        pass

    def power_on(self, buttons: bool = False) -> None:
        """Switch the wheel back on, after a cut or by hand."""
        self.device.power_cycle(buttons)


def rehearse(stock: StockPackage, program: bytes, note: Path, *, fault: str | None = None,
             loader: Loader = Loader(), say: Callable[[str], None] = print) -> bool:
    """Install and go back, with a fault halfway through each if asked. True if stock is back."""
    device = BootDevice(stock, loader, (program,))
    link = SimulatedLink(device, {STOCK: stock.part(MAIN), OURS: program})
    for goal in (OURS, STOCK):
        say(f"\n{'Install OpenVelocity' if goal == OURS else 'Put stock back'}")
        installer = Installer(link, stock, program, note, lambda text: say(f"  {text}"))
        halfway = len(link.sent) + len(installer.plans[goal]) // 2
        link.cut_at = halfway if fault == "cut" else None
        link.lose = {halfway} if fault == "lost" else set()
        for _ in range(3):
            try:
                installer._change(goal)
                break
            except InstallError as exc:
                say(f"  STOPPED: {exc}")
                buttons = link.look().state == SILENT
                say("  (switching the wheel on" + (" with View held)" if buttons else ")"))
                link.power_on(buttons)
    return device.runs(stock) and not note.exists()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m openvelocity.installer",
                                     description="Play an install and a return to stock on a simulated wheel.")
    parser.add_argument("program", type=Path, help="our main program, from openfw/build.py")
    parser.add_argument("--archive", help="the private firmware archive")
    parser.add_argument("--fault", choices=("cut", "lost"), help="cut the power, or lose a message, halfway")
    parser.add_argument("--forgets", action="store_true", help="a loader that forgets it was updating after a power cut")
    args = parser.parse_args(argv)
    print("SIMULATION. No real wheel is involved.")
    try:
        stock, program = load_stock(config.resolve_archive(args.archive)), check_program(args.program.read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            fine = rehearse(stock, program, Path(folder) / "update.json", fault=args.fault,
                            loader=Loader(keeps_note=not args.forgets))
    except (InstallError, PackageError, SimulationError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\nStock is back, byte for byte." if fine else "\nSTOCK IS NOT BACK.")
    return 0 if fine else 1


if __name__ == "__main__":
    raise SystemExit(main())
