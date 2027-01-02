"""The connection to a real wheel. The only file here that can write to one (decisions 0012 and 0016).

    python -m openvelocity.real_link listen
    python -m openvelocity.real_link look  OUR_MAIN.bin [--archive DIR]
    python -m openvelocity.real_link stock OUR_MAIN.bin [--archive DIR] [--write]
    python -m openvelocity.real_link ours  OUR_MAIN.bin [--archive DIR] [--write]

The same with `--part pedals` in front of the action reaches the pedals on their own USB plug instead (`PedalsLink`).

Without --write nothing is sent. With it, a person has to type a sentence first. **Only the owner runs it with --write, and
each run needs their own yes.** No agent and no test may.

What keeps it narrow:
- `Gate` holds the planned messages. Each one is compared with the plan right before it leaves, and only the main chip is in it.
- The pedals have a connection of their own, a plan of their own and their own update mode. Neither can reach the other's.
- It talks to one wheel: stock 1.92, ours, or the update mode seen on the owner's wheel. Two wheels, or anything else: stop.
- After a missing answer only a new start from the erase gets through, three in all. So "finish" never follows a gap.
- It hears the wheel through the USBPcap recorder (cable.py). Without that it doesn't even ask for update mode.
- It can't read the wheel's memory and has no message for motor values or calibration.

`ScreenLink` writes our look into the screen (decision 0013): only the two approved files, only while the wheel runs stock, and it never
asks for update mode.

`WheelSettings` is the app's way to our own program's settings (decision 0016). It has nothing to do with the install:
it only talks to a wheel that runs ours, and only about the one settings report.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Protocol

from . import cable, config, installer, inventory, package, screen_update, settings
from .identity import (PEDALS_ID, REPORT_ID, SIZE, STOCK_VENDOR, USB_IDS, Firmware, NotOurs, Usb, looks_like_ours, recognise, runs_stock,
                       recognise_pedals)
from .installer import (GONE, MARKED, OURS, PROGRESS, RUNNING, STOCK, TRIES, UNKNOWN, UPDATING, CHIPS, ChipsInstaller, Installer,
                        InstallError, PedalsInstaller, Seen, chips_of, part_of)
from .updater_sim import (BLOCK_DATA, ENTER_BOOT_PACKET, ERASED, FINISH_PACKET, MAIN, PANEL, RADIO, answer_verdict, boot_packet_erase)

RACE, UPDATE_MODE, PS5 = 0x7077, 0x7078, (0x7092, 0x7093)
UPDATE_MODE_USB = Usb(STOCK_VENDOR, UPDATE_MODE, 0x0032, 0xFF00, 1, 9, 63, 0)
"""Release 0.32 and the usage were seen on the owner's wheel (EV-324), the lengths are in the loader's descriptor (EV-249)."""
PEDALS, PEDALS_UPDATE = 0x7079, 0x7080
PEDALS_UPDATE_USB = Usb(STOCK_VENDOR, PEDALS_UPDATE, 0x0003, 0xFF00, 1, 9, 63, 0)
"""From the loader in the owner's file, run in simulation (EV-382). Never seen on real pedals."""
ENTER_PEDALS = bytes((0x64, 0xFE, 1))
RIM, RIM_UPDATE, RIM_OURS = (0x11FF, 0xF215), (STOCK_VENDOR, 0x9699), (0x1209, 0x0002)
"""The rim on its own USB socket (EV-381). Only looked at: nobody has seen what its update mode answers."""
COMMAND_LENGTH = 64            # the report that carries 67 64, in stock and in ours
PACE = 0.03                    # s between two messages, as the stock Tuner does. 3 ms worked too, once (EV-344)
ANSWER_WAIT = 15.0             # s. The main chip's erase took 3.4 s on the owner's wheel (EV-341)
SCREEN_PACE = 0.002            # s between two messages for the screen. The stock Tuner needed 155 s for 74,000 (EV-396)
COMES_BACK = 60.0              # s. As long as the stock Tuner waits for the wheel
DEAF = "The USB recorder doesn't hear the wheel, so its answers would be missed. "
XBOX_FORM = ("The wheel is in update mode for an Xbox, which this tool can't use. Nothing was sent. Unplug the power adapter and USB, "
             "wait 30 seconds, hold only View (two squares, not Menu), plug in the adapter and then USB, and hold it 5 more seconds.")
TUNER = "The stock Tuner is open. Close it, also in the tray, and start again. Nothing was sent."
PRESS = "If the wheel is dark, hold its power button for one second."
REFUSED = ("The wheel refused {what} (answer {verdict:02x}), so this tool stopped. That program may already be erased. Leave the wheel on and put "
           "stock back with the stock Tuner.")


class Pipe(Protocol):
    def write(self, report: bytes) -> None: ...
    def read(self, seconds: float) -> bytes | None: ...
    def close(self) -> None: ...


class Bus(Protocol):
    """What the link needs from a computer. Any failure is an OSError."""

    def devices(self) -> list[tuple[Usb, str]]: ...
    def open(self, path: str, alone: bool) -> Pipe: ...
    def feature(self, path: str, report: int, length: int) -> bytes | None: ...

    def hears(self, usb: Usb) -> bool:
        """Would an answer from this wheel reach us? Found out without sending anything."""
        ...

    def tuner_is_open(self) -> bool: ...

    def next_message(self, name: cable.Name, seconds: float) -> bytes | None:
        """What the wheel says next, by itself or as an answer."""
        ...

    def wait(self, seconds: float) -> None: ...
    def now(self) -> float: ...


class Gate:
    """Lets through the planned messages, in order, and nothing else."""

    def __init__(self, plan: Iterable[bytes], chips: tuple[int, ...] = (MAIN,)):
        self.plan = tuple(plan)
        if set(chips) - {RADIO, PANEL, MAIN} or not self._is_for(chips):   # never the motor
            raise InstallError("This plan has messages that may not go to a real wheel.")
        self.next, self.starts, self.gap, self.closed = 0, 0, False, False

    def _is_for(self, tags: tuple[int, ...]) -> bool:
        """An erase and then its blocks by number, for these chips in this order, and the end."""
        at = 0
        for tag in tags:
            if self.plan[at:at + 1] != (boot_packet_erase(tag),):
                return False
            first = at = at + 1
            while (at < len(self.plan) and len(self.plan[at]) == 64
                   and self.plan[at][:5] == bytes((1, tag, BLOCK_DATA)) + (at - first).to_bytes(2, "little")):
                at += 1
            if at == first:
                return False
        return self.plan[at:] == (FINISH_PACKET,)

    def check(self, packet: bytes) -> None:
        if packet == self.plan[0] and self.starts < TRIES:
            self.next, self.gap = 0, False
        if self.closed or self.gap or self.next >= len(self.plan) or packet != self.plan[self.next]:
            self.closed = True
            raise InstallError("Stopped before sending a message that isn't in the plan.")
        self.starts += self.next == 0
        self.next += 1
        self.closed = packet == FINISH_PACKET


def _named(packet: bytes) -> str:
    """A message in words, for the report. No part of the program is in it."""
    chip = {RADIO: "radio", PANEL: "panel", MAIN: "main chip"}.get(packet[1] & 0xF0, "pedals")
    return f"the erase for the {chip}" if len(packet) == 3 else f"block {int.from_bytes(packet[3:5], 'little')} for the {chip}"


class RealLink:
    simulated = False
    update_usb = UPDATE_MODE_USB
    enter_message = ENTER_BOOT_PACKET
    stock_version = installer.STOCK_VERSION
    erase_says_twice = True    # "taken", and ERASED when it is finished
    press = " " + PRESS
    chips: tuple[int, ...] = (MAIN,)   # `run` adds the radio and the panel when a person asked for them

    def __init__(self, bus: Bus, write: bool = False, say: Callable[[str], None] = lambda text: None,
                 patience: float = 5):
        self.bus, self.may_write, self.say, self.patience = bus, write, say, patience
        self.gate: Gate | None = None
        self.pipe: Pipe | None = None
        self.sent = -PACE

    def arm(self, plan: list[bytes]) -> None:
        """The installer names what it is going to send."""
        if not self.may_write:
            raise InstallError("This is a dry run, so nothing was sent.")
        self.gate = Gate(plan, self.chips)

    def close(self) -> None:
        if self.pipe:
            self.pipe.close()
        self.pipe = None

    # -- finding the wheel ----------------------------------------------------------------------
    def _find(self) -> tuple[Usb, str] | None:
        """The one wheel. Windows shows a wheel as several devices; only one of them takes our messages."""
        found, xbox = [], False
        for usb, path in self.bus.devices():
            if usb.vendor == STOCK_VENDOR and usb.product in PS5:
                raise InstallError("This wheel is in PS5 mode, or is the PS5 model. Only the PC and Xbox one is supported.")
            if (usb.vendor, usb.product, usb.usage_page, usb.output_length) == (STOCK_VENDOR, UPDATE_MODE, 1, 0):
                xbox = True  # Windows' Xbox driver makes this part about 3 s after the wheel appears (EV-349)
            elif (usb.vendor, usb.product) == (STOCK_VENDOR, UPDATE_MODE) and usb != UPDATE_MODE_USB:
                if usb.usage_page == UPDATE_MODE_USB.usage_page or usb.release != UPDATE_MODE_USB.release:
                    raise InstallError("This wheel's update mode isn't the one this tool knows. Nothing was sent to it.")
            elif (usb == UPDATE_MODE_USB or looks_like_ours(usb)
                  or (usb.vendor, usb.product, usb.usage_page, usb.usage) == (STOCK_VENDOR, RACE, 1, 4)):
                found.append((usb, path))
        if len(found) > 1:
            raise InstallError(f"Found {len(found)} wheels. Connect only one.")
        if xbox and not found:
            raise InstallError(XBOX_FORM)
        return found[0] if found else None

    def _until(self, good: Callable[[int | None], bool], seconds: float) -> bool:
        """Wait for a product number, or for none."""
        end = self.bus.now() + seconds
        while True:
            try:
                found = self._find()
                if good(found[0].product if found else None):
                    return True
            except (OSError, InstallError):  # it is just coming or going. `look` reports what stays wrong
                pass
            if self.bus.now() >= end:
                return False
            self.bus.wait(0.25)

    def look(self) -> Seen:
        self._until(lambda product: product is not None, self.patience)
        try:
            found = self._find()
        except OSError as exc:
            raise InstallError("Windows didn't let this tool look at the wheel. Unplug USB, plug it in and try again.") from exc
        if not found:
            return Seen(GONE)
        usb, path = found
        if usb == self.update_usb:
            return Seen(UPDATING)
        if runs_stock(usb) or isinstance(self, PedalsLink) and usb.vendor == STOCK_VENDOR:
            known = self._takes_commands(usb)
            return Seen(RUNNING, STOCK if known else UNKNOWN, f"{usb.release >> 8:x}.{usb.release & 0xFF:02x}")
        try:
            ours = self._recognise(usb, lambda: (self.bus.feature(path, REPORT_ID, usb.feature_length) or b"")[:SIZE])
        except (NotOurs, OSError):
            return Seen(RUNNING, UNKNOWN)
        return Seen(RUNNING, OURS, f"{ours.stock >> 8:x}.{ours.stock & 0xFF:02x}", str(ours))

    def _takes_commands(self, usb: Usb) -> bool:
        return usb.output_length == COMMAND_LENGTH

    def _recognise(self, usb: Usb, read: Callable[[], bytes | None]) -> Firmware:
        return recognise(usb, read)

    # -- the three kinds of message -----------------------------------------------------------------
    def enter(self) -> None:
        if not self.gate:
            raise InstallError("Nothing is planned, so update mode stays closed.")
        seen, found = self.look(), self._find()
        if seen.state != RUNNING or seen.program not in (STOCK, OURS) or seen.version != self.stock_version or not found:
            raise InstallError("This isn't a wheel this tool knows. Nothing was sent.")
        if not self.bus.hears(found[0]):
            raise InstallError(DEAF + "Nothing was sent.")
        if self.bus.tuner_is_open():   # again: it may have been opened since, and it starts an update by itself (EV-077)
            raise InstallError(TUNER)
        try:
            pipe = self.bus.open(found[1], False)
            try:
                pipe.write(self.enter_message.ljust(found[0].output_length, b"\0"))
            finally:
                pipe.close()
        except OSError as exc:
            raise ConnectionError(str(exc)) from exc
        self._until(lambda product: product == self.update_usb.product, COMES_BACK)

    def send(self, packet: bytes) -> bool:
        if not self.gate:
            raise InstallError("Nothing is planned, so nothing may be sent.")
        try:
            if not self.pipe:
                found = self._find()
                if not found or found[0] != self.update_usb:
                    raise ConnectionError("the wheel isn't in update mode")
                # alone: the stock Tuner starts an update by itself when it sees update mode (EV-077)
                if not self.bus.hears(found[0]):
                    raise InstallError(DEAF + "It is in update mode and nothing was erased. Run this again.")
                self.pipe = self._alone(found[1])
                if self._tuner():   # it may have begun before this tool had the wheel to itself
                    raise InstallError("The stock Tuner is open, and the wheel is in update mode. Let the Tuner finish if it is "
                                       "updating the wheel. If not, close it, also in the tray, and run this again.")
            while self.pipe.read(0) is not None:  # an old answer must not count for this message
                pass
            self.gate.check(packet)
            length = self.update_usb.output_length
            self.bus.wait(max(0.0, self.sent + PACE - self.bus.now()))
            self.sent = self.bus.now()
            self.pipe.write(packet[:length].ljust(length, b"\0"))  # only filling is cut off
            if packet == FINISH_PACKET:
                self.close()
                self._until(lambda product: product != self.update_usb.product, 10)
                back = lambda product: product not in (None, self.update_usb.product)  # noqa: E731
                if not self._until(back, 8):  # both programs wait for their button after a restart
                    self.say("Everything is written." + self.press)
                    self._until(back, COMES_BACK)
                return True
            return self._answered(packet)
        except OSError as exc:  # ConnectionError is one too
            self.close()
            raise ConnectionError(str(exc)) from exc
        except InstallError:
            self.close()
            raise

    def _tuner(self) -> bool:
        try:
            return self.bus.tuner_is_open()
        except (InstallError, OSError):   # must not hide the refusal
            return False

    def _alone(self, path: str) -> Pipe:
        for _ in range(10):  # Windows itself looks at a device that just arrived
            try:
                return self.bus.open(path, True)
            except PermissionError as exc:
                problem = exc
                self.bus.wait(0.5)
        raise InstallError(f"The wheel is in update mode, but {problem.strerror}. Nothing was erased. Then run this again.")

    def _answered(self, packet: bytes) -> bool:
        assert self.gate and self.pipe
        erase, taken, end = len(packet) == 3, False, self.bus.now() + ANSWER_WAIT
        while (left := end - self.bus.now()) > 0:
            verdict = answer_verdict(self.pipe.read(left))
            if verdict is None:
                continue
            if verdict == 0:
                taken = True
            elif verdict != ERASED:
                self.gate.closed = True
                text = REFUSED.format(what=_named(packet), verdict=verdict)
                if self._tuner():
                    text = "The stock Tuner is open and may have cut in. " + text
                raise InstallError(text)
            if taken and (verdict == ERASED or not erase or not self.erase_says_twice):  # after an erase the first block waits for both answers
                return True
        self.gate.gap = True
        return False

    # -- not its job --------------------------------------------------------------------------------
    def settings(self) -> bytes | None:
        return None

    def set_settings(self, data: bytes) -> bool:
        return False


class PedalsLink(RealLink):
    """The pedals on their own USB plug. Nothing here can find, or be found by, a wheel."""

    update_usb = PEDALS_UPDATE_USB
    enter_message = ENTER_PEDALS
    stock_version = PedalsInstaller.stock_version
    erase_says_twice = False
    press = " Leave the pedals plugged in."

    def _find(self) -> tuple[Usb, str] | None:
        found = []
        for usb, path in self.bus.devices():
            if (usb.vendor, usb.product) == (STOCK_VENDOR, PEDALS_UPDATE):
                if usb == self.update_usb:
                    found.append((usb, path))
                elif usb.release != self.update_usb.release or usb.usage_page == self.update_usb.usage_page:
                    raise InstallError("These pedals' update mode isn't the one this tool knows. Nothing was sent to it.")
            elif (usb.vendor, usb.product) in ((STOCK_VENDOR, PEDALS), PEDALS_ID) and (usb.usage_page, usb.usage) == (1, 4):
                found.append((usb, path))
        if len(found) > 1:
            raise InstallError(f"Found {len(found)} sets of pedals. Connect only one.")
        return found[0] if found else None

    def _takes_commands(self, usb: Usb) -> bool:
        return (usb.input_length, usb.output_length) == (10, 63)

    def _recognise(self, usb: Usb, read: Callable[[], bytes | None]) -> Firmware:
        return recognise_pedals(usb, read)


def look_at_rim(bus: "WindowsBus") -> Seen:
    """What a rim on its own USB cable says about itself when it is plugged in. There is no connection that writes to one."""
    try:
        found = bus.devices()
    except OSError as exc:
        raise InstallError("Windows didn't let this app look at the rim. Unplug it and plug it in again.") from exc
    for usb, _ in found:
        name = (usb.vendor, usb.product)
        if name == RIM_UPDATE:  # all of it: this is the part nobody has seen
            return Seen(UPDATING, build=f"{usb.vendor:04X}:{usb.product:04X} {usb.release >> 8:x}.{usb.release & 0xFF:02x}, use "
                                        f"{usb.usage_page:X}:{usb.usage:X}, lengths {usb.input_length} {usb.output_length} {usb.feature_length}")
        if name == RIM and usb.usage_page == 1:
            return Seen(RUNNING, STOCK, f"{usb.release >> 8:x}.{usb.release & 0xFF:02x}")
        if name == RIM_OURS and usb.usage_page == 1:
            return Seen(RUNNING, OURS)
    return Seen(GONE)


# -- settings of our own program ------------------------------------------------------------------


class SettingsBus(Protocol):
    def devices(self) -> list[tuple[Usb, str]]: ...
    def feature(self, path: str, report: int, length: int) -> bytes | None: ...
    def set_feature(self, path: str, data: bytes) -> bool: ...


class WheelSettings:
    """The settings of a wheel that runs our program, for `open_wheel.SettingsStore`.

    Every call finds the wheel again and checks that it is ours, so a stock wheel never gets a message."""

    simulated = False

    def __init__(self, bus: SettingsBus):
        self.bus = bus

    def _wheel(self) -> tuple[Usb, str]:
        try:
            found = [(usb, path) for usb, path in self.bus.devices() if usb.vendor == STOCK_VENDOR or looks_like_ours(usb)]
        except OSError as exc:
            raise NotOurs("Windows didn't let the app look at the wheel. Try again.") from exc
        ours = [(usb, path) for usb, path in found if looks_like_ours(usb)]
        if len(ours) > 1:
            raise NotOurs("Found two wheels. Connect only one.")
        if not ours:
            raise NotOurs("This wheel runs the stock firmware. Its settings are in the stock Tuner; ours appear here once "
                          "OpenVelocity is installed." if found else "No wheel found. Connect it and switch it on.")
        return ours[0]

    def _ask(self, report: int, size: int) -> bytes | None:
        usb, path = self._wheel()
        try:
            data = self.bus.feature(path, report, usb.feature_length)
        except OSError:
            return None
        return data[:size] if data and data[0] == report else None

    def usb(self) -> Usb:
        return self._wheel()[0]

    def identity(self) -> bytes | None:
        return self._ask(REPORT_ID, SIZE)

    def read(self) -> bytes:
        data = self._ask(settings.REPORT_ID, 1 + settings.SIZE)
        if data is None or len(data) != 1 + settings.SIZE:
            raise settings.SettingsError("the wheel doesn't answer")
        return data[1:]

    def write(self, data: bytes) -> bool:
        settings.decode(data)  # raises for anything the wheel wouldn't take. Strengths: 0 to 100%, allowed by the owner
        usb, path = self._wheel()
        recognise(usb, self.identity)
        if usb.feature_length != 1 + settings.SIZE:
            raise NotOurs("This wheel's settings have another size than this app knows.")
        try:
            return self.bus.set_feature(path, bytes([settings.REPORT_ID]) + data)
        except OSError:
            return False


# -- Windows ------------------------------------------------------------------------------------------


class ScreenLink:
    """The way to the real screen, for `screen_update.Writer`. Stock's main program passes the messages on, as it does for the stock Tuner."""

    simulated = False

    def __init__(self, bus: Bus, write: bool = False, say: Callable[[str], None] = lambda text: None):
        self.bus, self.may_write, self.wheel = bus, write, RealLink(bus, False, say)
        self.gate: screen_update.Gate | None = None
        self.pipe: Pipe | None = None

    def close(self) -> None:
        if self.pipe:
            self.pipe.close()
        self.pipe = None

    def stock_runs(self) -> bool:
        seen = self.wheel.look()
        return seen.state == RUNNING and seen.program == STOCK and seen.version == installer.STOCK_VERSION

    def arm(self, step: screen_update.Step, spare: int) -> None:
        if not self.may_write:
            raise InstallError("This is a dry run, so nothing was sent.")
        if step.fingerprint != screen_update.APPROVED.get(step.name):
            raise InstallError("This isn't a screen file this tool was made for. Nothing was sent.")
        found = self.wheel._find()
        if not found or not self.stock_runs() or found[0].output_length != screen_update.LENGTH:
            raise InstallError("The wheel has to run stock for this. Nothing was sent.")
        if not self.bus.hears(found[0]):
            raise InstallError(DEAF + "Nothing was sent.")
        if self.bus.tuner_is_open():
            raise InstallError(TUNER)
        self.close()
        # not alone: Windows itself keeps game controllers open. What only others read does no harm
        self.pipe, self.gate = self.bus.open(found[1], False), screen_update.Gate(step, spare)

    def send(self, packet: bytes) -> None:
        if not self.gate or not self.pipe:
            raise InstallError("Nothing is planned, so nothing may be sent.")
        try:
            self.gate.check(packet)
            self.bus.wait(SCREEN_PACE)
            self.pipe.write(packet)
        except OSError as exc:
            self.close()
            raise ConnectionError(str(exc)) from exc

    def answer(self, seconds: float) -> bytes | None:
        end = self.bus.now() + seconds
        try:
            while (left := end - self.bus.now()) > 0:
                message = self.bus.next_message((STOCK_VENDOR, RACE), left)
                if message and message[0] == screen_update.REPORT:
                    return message
        except OSError as exc:
            raise ConnectionError(str(exc)) from exc
        return None

    def back(self) -> bool:
        self.close()
        self.wheel._until(lambda product: product is None, 10)
        return self.wheel._until(lambda product: product == RACE, COMES_BACK)


class WindowsPipe:
    """One open device. Also works on an ordinary file, which is how it is tested without a wheel.

    With an `ear`, answers come from the recorder."""

    WRITE_WAIT = 3000  # ms

    def __init__(self, path: str, alone: bool, length: int = 9, ear: cable.Ear | None = None,
                 name: cable.Name = (STOCK_VENDOR, UPDATE_MODE)):
        from . import hid_windows as hw

        self.hw, self.length, self.event, self.ear, self.name = hw, length, None, ear, name
        share = 0 if alone else hw.FILE_SHARE_READ | hw.FILE_SHARE_WRITE
        self.handle = hw.kernel32.CreateFileW(path, hw.GENERIC_READ | 0x40000000, share, None, hw.OPEN_EXISTING,
                                              hw.FILE_FLAG_OVERLAPPED, None)  # 0x40000000 is GENERIC_WRITE
        if self.handle == hw.INVALID_HANDLE_VALUE:
            self.handle = None
            raise self._error()
        self.event = hw.kernel32.CreateEventW(None, True, False, None)
        if not self.event:
            self.close()
            raise self._error()

    @staticmethod
    def _error() -> OSError:
        import ctypes

        code = ctypes.get_last_error()
        if code in (5, 32):  # access denied, sharing violation
            return PermissionError(code, "another program is using the wheel: close the stock Tuner, games and Steam")
        return OSError(code, ctypes.FormatError(code).strip())

    def write(self, report: bytes) -> None:
        import ctypes
        from ctypes import wintypes

        k, op, done = self.hw.kernel32, self.hw._Overlapped(hEvent=self.event), wintypes.DWORD()
        k.WriteFile.restype = wintypes.BOOL
        k.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, self.hw._DWP, self.hw._OVP]
        k.ResetEvent(self.event)
        data = ctypes.create_string_buffer(report, len(report))
        if not k.WriteFile(self.handle, data, len(report), None, ctypes.byref(op)) and ctypes.get_last_error() != 997:
            raise self._error()
        if not k.GetOverlappedResultEx(self.handle, ctypes.byref(op), ctypes.byref(done), self.WRITE_WAIT, False):
            error = self._error()
            k.CancelIoEx(self.handle, ctypes.byref(op))  # and wait, before the buffers go away
            k.GetOverlappedResult(self.handle, ctypes.byref(op), ctypes.byref(done), True)
            raise error
        if done.value < len(report):
            raise OSError("Windows sent only part of a message")

    def read(self, seconds: float) -> bytes | None:
        if self.ear:
            return self.ear.read(self.name, seconds)
        return self.hw._read_one(self.handle, self.event, self.length, max(1, round(seconds * 1000)))

    def close(self) -> None:
        for handle in (self.event, self.handle):
            if handle:
                self.hw.kernel32.CloseHandle(handle)
        self.event = self.handle = None


class WindowsBus:
    part = "wheel"   # the whole bus sees the wheel, or the pedals, or the rim on its own cable
    say: Callable[[str], None] = staticmethod(lambda text: print(text, flush=True))   # `main` gives it the place where the person looks

    def __init__(self, awake: bool = True, part: str = "wheel") -> None:
        self.part = part
        if sys.platform != "win32":
            raise InstallError("A real wheel can only be changed from Windows.")
        from . import hid_windows

        self.hw = hid_windows
        self.recorder: cable.Recorder | None = None
        if awake:
            hid_windows.kernel32.SetThreadExecutionState(0x80000001)  # keep the computer awake while this runs

    def devices(self) -> list[tuple[Usb, str]]:
        found = []
        for vendor, product in NAMES[self.part]:
            for path in self.hw.hid_device_paths(vendor, product):
                usb = Usb.from_caps(vendor, product, self.hw.query_caps(path))
                if usb:
                    found.append((usb, path))
                elif vendor == STOCK_VENDOR:
                    raise OSError("the device can't be looked at")
        return found

    def open(self, path: str, alone: bool) -> Pipe:
        if self.part not in ("wheel", "pedals"):
            raise OSError("this part is only looked at")
        return WindowsPipe(path, alone, ear=self.recorder.ear if self.recorder else None,
                           name=(STOCK_VENDOR, PEDALS_UPDATE if self.part == "pedals" else UPDATE_MODE))

    def listen(self, names: list[cable.Name]) -> cable.Name:
        """Start the recorder on the wheel's hub."""
        import ctypes

        if not ctypes.windll.shell32.IsUserAnAdmin():
            raise InstallError("The USB recorder needs PowerShell opened as administrator.")
        try:
            self.recorder, name = cable.find(names)
        except (OSError, subprocess.SubprocessError) as exc:
            raise InstallError(f"The USB recorder doesn't work, so nothing was started: {exc}") from exc
        return name

    def hears(self, usb: Usb) -> bool:
        """Update mode says nothing by itself, so there it must do that the recorder saw it arrive. Ours is silent while nobody touches it, so it is
        asked for its name. Otherwise a message counts."""
        name = (usb.vendor, usb.product)
        start, asked, updating = time.monotonic(), False, usb in (UPDATE_MODE_USB, PEDALS_UPDATE_USB)
        while self.recorder and time.monotonic() < start + 30:
            ear = self.recorder.ear
            if ear.knows(name) and (updating or ear.count[name] or name in ear.named):
                return True
            if looks_like_ours(usb) or name == PEDALS_ID:
                self._ask_name(usb)
            if not asked and not updating and time.monotonic() > start + 3:
                asked = True  # left alone, stock speaks every 3 s
                self.say("Press a pedal a few times, so that they say something." if self.part == "pedals" else
                      "Turn the rim a little, so that the wheel says something.")
            time.sleep(0.1)
        return False

    def tuner_is_open(self) -> bool:
        return tuner_is_open()

    def next_message(self, name: cable.Name, seconds: float) -> bytes | None:
        if not self.recorder:
            raise OSError("the recorder isn't running")
        return self.recorder.ear.read(name, seconds)

    def _ask_name(self, usb: Usb) -> None:
        """Only so that the recorder can hear the answer."""
        try:
            for found, path in self.devices():
                if found == usb:
                    self.feature(path, REPORT_ID, usb.feature_length)
        except OSError:   # then it has to speak by itself
            pass

    def stop(self) -> None:
        if self.recorder:
            self.recorder.stop()
        self.recorder = None

    def feature(self, path: str, report: int, length: int) -> bytes | None:
        """Ask for a report. Used for two only: our own program's name and its settings."""
        import ctypes
        from ctypes import wintypes

        hw = self.hw
        hw.hid.HidD_GetFeature.restype = wintypes.BOOLEAN
        hw.hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
        handle = hw.kernel32.CreateFileW(path, 0, hw.FILE_SHARE_READ | hw.FILE_SHARE_WRITE, None, hw.OPEN_EXISTING, 0, None)
        if handle == hw.INVALID_HANDLE_VALUE:
            raise WindowsPipe._error()
        try:
            data = ctypes.create_string_buffer(bytes([report]), length)
            return data.raw if hw.hid.HidD_GetFeature(handle, data, length) else None
        finally:
            hw.kernel32.CloseHandle(handle)

    def set_feature(self, path: str, data: bytes) -> bool:
        """Only for the settings of our own program, which `WheelSettings` checked."""
        import ctypes
        from ctypes import wintypes

        if data[:1] != bytes([settings.REPORT_ID]) or len(data) != 1 + settings.SIZE:
            raise InstallError("Stopped before sending something that isn't our settings report.")
        hw = self.hw
        hw.hid.HidD_SetFeature.restype = wintypes.BOOLEAN
        hw.hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
        handle = hw.kernel32.CreateFileW(path, 0, hw.FILE_SHARE_READ | hw.FILE_SHARE_WRITE, None, hw.OPEN_EXISTING, 0, None)
        if handle == hw.INVALID_HANDLE_VALUE:
            raise WindowsPipe._error()
        try:
            return bool(hw.hid.HidD_SetFeature(handle, ctypes.create_string_buffer(data, len(data)), len(data)))
        finally:
            hw.kernel32.CloseHandle(handle)

    def wait(self, seconds: float) -> None:
        if seconds < 0.01:   # Windows may sleep 16 ms instead, and the screen takes 53,000 messages
            end = time.perf_counter() + seconds
            while time.perf_counter() < end:
                pass
        else:
            time.sleep(seconds)

    def now(self) -> float:
        return time.monotonic()


def tuner_is_open(listing: str | None = None) -> bool:
    """Is the vendor's app running? It comes from the Microsoft Store, so its package's name counts as well as its program's.
    Raises InstallError if that can't be found out."""
    if listing is None:
        try:
            listing = "".join(subprocess.run(["tasklist", *more, "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace",
                                             timeout=30, check=True, creationflags=cable.NO_WINDOW).stdout for more in ((), ("/APPS",)))
        except (OSError, subprocess.SubprocessError) as exc:
            raise InstallError("Can't tell whether the stock Tuner is open, so nothing was started.") from exc
    return "velocityone" in listing.lower()


def told(path: Path, show: Callable[[str], None] = lambda text: print(text, flush=True)) -> Callable[[str], None]:
    """Says things here, and keeps them in a file so that the app's page can show them too."""
    path.write_text("", encoding="utf-8")

    def say(text: str) -> None:
        show(text)
        if not text.startswith("{"):  # the long list from `inspect`
            try:
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(text + "\n")
            except OSError:  # must never stop an update
                pass
    return say


# -- the command ----------------------------------------------------------------------------------------


GOALS = {"stock": STOCK, "marked": MARKED, "ours": OURS}


def sentence(goal: str, part: str = "wheel") -> str:
    return f"write {goal} to my {'radio and panel' if part == 'chips' else part}"


def run(link: RealLink, action: str, program: bytes, stock, note: Path, ask: Callable[[str], str],
        say: Callable[[str], None] = print, chips: dict[str, bytes] | None = None) -> int:
    """`action` is look or one of GOALS. Returns 0 if all is well."""
    pedals = isinstance(link, PedalsLink)
    if chips and not pedals:
        link.chips = (*(CHIPS[name].tag for name in CHIPS if name in chips), MAIN)
    tool = (ChipsInstaller(link, stock, program, note, say, chips=chips) if chips and not pedals else
            (PedalsInstaller if pedals else Installer)(link, stock, program, note, say))
    found = tool.inspect()
    say(json.dumps(found, indent=1))
    if action == "look":
        say("Nothing was sent.")
        return 0
    goal = GOALS[action]
    if goal not in tool.plans:
        raise InstallError("The changed stock program can only be made from the stock file it was written for.")
    if not link.may_write:
        say(f"DRY RUN. {found['would send'][goal]['messages']} messages for the {tool.chip} chip would put {goal} on it. Nothing was sent.")
        return 0
    say(tool.warning.format(goal=goal))
    wanted = sentence(goal, "pedals" if pedals else part_of(chips) if chips else "wheel")
    if ask(f'Type "{wanted}" to go on: ').strip() != wanted:
        say("Not the sentence. Nothing was sent.")
        return 1
    try:
        {STOCK: lambda: tool.restore(again=True), MARKED: tool.mark, OURS: tool.install}[goal]()
    finally:
        link.close()
        try:
            tool.report(note.with_name("pedals-report.json" if pedals else "report.json"))
        except (InstallError, OSError) as exc:  # must not hide what happened
            say(f"No report was written: {exc}")
    return 0


def write_screen(link: ScreenLink, name: str, steps: tuple[screen_update.Step, screen_update.Step], note: Path, ask: Callable[[str], str],
                 say: Callable[[str], None] = print) -> int:
    """One of the two steps. The pages wait until the pictures are there, or they would show nothing."""
    number = [s.name for s in steps].index(name)
    if number and not installer.pictures_written(note):
        raise InstallError("Write our pictures first, and look at the screen. Nothing was sent.")
    writer = screen_update.Writer(link, steps, say)
    if not link.may_write:
        say(f"DRY RUN. {len(steps[number].blocks)} blocks would go to the screen. Nothing was sent.")
        return 0
    wanted = f"write our {name} to my screen"
    say("This writes into the wheel's screen. The screen has never taken our files. " + screen_update.BACK)
    if ask(f'Type "{wanted}" to go on: ').strip() != wanted:
        say("Not the sentence. Nothing was sent.")
        return 1
    try:
        writer.write(number)
    finally:
        link.close()
    if not number:
        note.write_text(json.dumps({"pictures": steps[0].fingerprint}), encoding="utf-8")
        say("Now look at the wheel's screen. Nothing on it may have changed. If something did, stop here and run the Tuner's Part Two.")
    return 0


PEDAL_SETS = [(STOCK_VENDOR, PEDALS), (STOCK_VENDOR, PEDALS_UPDATE), PEDALS_ID]
WHEELS = [(STOCK_VENDOR, RACE), (STOCK_VENDOR, UPDATE_MODE), *sorted(USB_IDS)]
NAMES = {"wheel": [*WHEELS, *((STOCK_VENDOR, p) for p in PS5)], "pedals": PEDAL_SETS, "rim": [RIM, RIM_UPDATE, RIM_OURS]}


def listen(bus: WindowsBus, seconds: float = 10.0) -> dict:
    """Proof, without sending anything, that this computer hears the wheel live."""
    vendor, product = name = bus.listen(WHEELS)
    print(f"Turn the rim and press a few buttons for {seconds:.0f} seconds.", flush=True)
    assert bus.recorder
    lengths: dict[str, int] = {}
    ear, end = bus.recorder.ear, time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        message = ear.read(name, left)
        if message:
            kind = f"report {message[0]:02x}, {len(message)} bytes"
            lengths[kind] = lengths.get(kind, 0) + 1
    return {"wheel": f"{vendor:04X}:{product:04X}", "messages heard": sum(lengths.values()), "kinds": lengths,
            "longest delay, ms": round(ear.delay * 1000),
            "hears the wheel": bool(lengths)}


def main(argv: list[str] | None = None, person=None) -> int:
    """`person` stands for somebody who already said yes in the app (`desktop.Pressed`). Without one it is the command window, where they type."""
    parser = argparse.ArgumentParser(prog="python -m openvelocity.real_link", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--part", choices=("wheel", "panel", "radio", "chips", "pedals", *installer.SCREEN), default="wheel",
                        help="the wheel's main chip, its control panel, its radio, those two together, the pedals on their own USB, or a step for the screen")
    parser.add_argument("action", choices=("listen", "look", *GOALS))
    parser.add_argument("program", type=Path, nargs="?", help="our package or main program")
    parser.add_argument("--archive", help="the private firmware archive")
    parser.add_argument("--stock", type=Path, help="the stock file for that part by itself, instead of --archive")
    parser.add_argument("--write", action="store_true", help="really do it. Only with the owner's yes for this run")
    parser.add_argument("--notes", type=Path, default=Path("generated/install"), help="where notes and the report go")
    args = parser.parse_args(argv)
    if args.action != "listen" and not args.program:
        parser.error("name our main program too")
    pedals = args.part == "pedals"
    if args.part != "wheel" and args.action in ("listen", "marked"):
        parser.error("that one is for the wheel only")
    screen = installer.SCREEN.get(args.part)
    if screen and args.action != "ours":
        parser.error("the stock Tuner's Part Two puts the screen back")
    bus: WindowsBus | None = None
    say: Callable[[str], None] = person._say if person else lambda text: print(text, file=sys.stderr)
    try:
        if args.write and not person and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise InstallError("--write needs a person at the keyboard.")
        if args.action == "listen":
            bus = WindowsBus()
            heard = listen(bus)
            print(json.dumps(heard, indent=1) + "\nNothing was sent.")
            return 0 if heard["hears the wheel"] else 1
        args.notes.mkdir(parents=True, exist_ok=True)
        say = told(args.notes / PROGRESS, *([person._say] if person else []))
        if screen:
            steps = package.read(args.program.read_bytes()).screen(*installer.load_screen_files(
                args.stock or Path(config.resolve_archive(args.archive)) / inventory.FIRMWARE_DIRNAME / installer.SCREEN_FILE))
            bus = WindowsBus()
            bus.say = say
            way = ScreenLink(bus, args.write, say)
            if person:
                person._watch(way)
            if args.write:
                if tuner_is_open():
                    raise InstallError(TUNER)
                bus.listen([(STOCK_VENDOR, RACE)])
            return write_screen(way, screen, steps, args.notes / installer.SCREEN_NOTE, person._ask if person else input, say)
        if pedals:
            stock: object = installer.load_pedals_file(args.stock or Path(config.resolve_archive(args.archive)) /
                                                       inventory.FIRMWARE_DIRNAME / installer.PEDALS_FILE)
            program = package.pedals_program(args.program)
        else:
            stock = (installer.load_stock_file(args.stock) if args.stock else
                     installer.load_stock(config.resolve_archive(args.archive)))
            program = package.main_program(args.program)
        chips = {name: package.chip_program(args.program, name) for name in chips_of(args.part)}
        bus = WindowsBus(part="pedals" if pedals else "wheel")
        bus.say = say
        link = (PedalsLink if pedals else RealLink)(bus, args.write, say)
        if person:
            person._watch(link)
        if args.write and tuner_is_open():
            raise InstallError(TUNER)
        if args.write:
            bus.listen(PEDAL_SETS if pedals else WHEELS)
        note = args.notes / ("pedals.json" if pedals else "update.json")
        return run(link, args.action, program, stock, note, person._ask if person else input, say, chips)
    except (InstallError, screen_update.ScreenError, package.PackageError, OSError) as exc:
        say(f"STOPPED: {exc}")
        return 1
    except KeyboardInterrupt:
        print("STOPPED by you. If an update had started, the wheel is still in update mode: leave it on and run the same "
              "command again.", file=sys.stderr)
        return 1
    finally:
        if bus:
            bus.stop()


if __name__ == "__main__":
    raise SystemExit(main())
