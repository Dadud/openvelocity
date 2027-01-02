"""Hear a wheel on the USB cable, live, through the USBPcap recorder. Read-only: it sends nothing and opens no wheel.

The loader's answers have 8 bytes where its own description announces 9 (EV-249, EV-341), and Windows may keep such a
message from programs. The recorder sits below that and caught every one. It hands over everything on a USB hub, typing
included, so `Ear` keeps the wheel's own messages and drops the rest at once. Nothing is written to disk.
"""
from __future__ import annotations

from collections import deque
import os
from pathlib import Path
import re
import struct
import subprocess
import threading
import time

from .identity import NAME, PEDALS_ID, REPORT_ID, STOCK_VENDOR, USB_IDS
from .usb_capture import LINKTYPE_USBPCAP, MAX_PACKET, parse_usbpcap

RECORDER = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "USBPcap" / "USBPcapCMD.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # or a black window flashes up
OURS = bytes([REPORT_ID]) + NAME.encode()   # how our firmware's answer to "who are you" begins
KEPT = 256      # messages per wheel. Only the newest matter
Name = tuple[int, int]   # vendor and product number


class Ear:
    """Takes a recording as it grows and keeps what wheels say."""

    def __init__(self) -> None:
        self.rest, self.started, self.problem = b"", False, ""
        self.addresses: dict[int, Name] = {}
        self.heard: dict[Name, deque[bytes]] = {}
        self.count: dict[Name, int] = {}
        self.named: set[Name] = set()   # answered by name since we listen. The recorder itself never makes that up, as it does descriptors
        self.delay = 0.0     # s, the longest between the recorder's clock and our getting a message
        self.news = threading.Condition()

    def feed(self, data: bytes) -> None:
        with self.news:
            if self.problem:
                return
            self.rest += data
            at = 0
            if not self.started:
                if len(self.rest) < 24:
                    return
                if self.rest[:4] != b"\xd4\xc3\xb2\xa1" or struct.unpack_from("<I", self.rest, 20)[0] != LINKTYPE_USBPCAP:
                    self._fail("the recorder didn't send a USB recording")
                    return
                self.started, at = True, 24
            while at + 16 <= len(self.rest):
                size = struct.unpack_from("<I", self.rest, at + 8)[0]
                if size > MAX_PACKET:
                    self._fail("the recording makes no sense")
                    return
                if at + 16 + size > len(self.rest):
                    break
                sec, micro = struct.unpack_from("<II", self.rest, at)
                self._packet(sec + micro / 1e6, self.rest[at + 16:at + 16 + size])
                at += 16 + size
            self.rest = self.rest[at:]
            self.news.notify_all()

    def _fail(self, problem: str) -> None:
        self.problem, self.rest = problem, b""
        self.news.notify_all()

    def end(self) -> None:
        with self.news:
            self._fail(self.problem or "the recorder stopped")

    def _packet(self, when: float, packet: bytes) -> None:
        event = parse_usbpcap(when, packet)
        if event is None:
            return
        d = event.data
        if event.transfer == "control" and len(d) >= 12 and d[:2] == b"\x12\x01":   # a device says what it is
            vendor, product = struct.unpack_from("<HH", d, 8)
            name = (vendor, product)
            if vendor == STOCK_VENDOR or name in USB_IDS or name == PEDALS_ID:
                if self.addresses.get(event.device) != name:
                    self.heard[name], self.count[name] = deque(maxlen=KEPT), 0
                self.addresses = {at: n for at, n in self.addresses.items() if n != name} | {event.device: name}
            else:
                self.addresses.pop(event.device, None)
        elif event.transfer == "control" and event.is_completion and d.startswith(OURS):
            if known := self.addresses.get(event.device):
                self.named.add(known)
        elif event.transfer == "interrupt" and event.endpoint & 0x80 and event.is_completion and d:
            known = self.addresses.get(event.device)
            if known:
                self.heard[known].append(d)
                self.count[known] += 1
                self.delay = max(self.delay, time.time() - when)

    def knows(self, name: Name) -> bool:
        with self.news:
            return not self.problem and name in self.addresses.values()

    def read(self, name: Name, seconds: float) -> bytes | None:
        """The next message. Raises OSError once the recorder is gone: silence would then mean nothing."""
        end = time.monotonic() + seconds
        with self.news:
            while True:
                if self.problem:
                    raise OSError(self.problem)
                if self.heard.get(name):
                    return self.heard[name].popleft()
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.news.wait(left)


class Recorder:
    """USBPcap on one hub, feeding an Ear. Needs administrator rights, as USBPcap does."""

    def __init__(self, hub: str, program: Path = RECORDER):
        self.ear = Ear()
        self.process = subprocess.Popen([str(program), "-d", hub, "-A", "--inject-descriptors", "-b", "67108864", "-o", "-"],
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        out = self.process.stdout
        assert out
        try:
            while data := os.read(out.fileno(), 1 << 16):
                self.ear.feed(data)
        except OSError:
            pass
        self.ear.end()

    def stop(self) -> None:
        self.process.kill()
        self.process.wait(5)


def hubs(program: Path = RECORDER) -> list[str]:
    listing = subprocess.run([str(program), "--extcap-interfaces"], capture_output=True, text=True, errors="replace", timeout=30,
                             creationflags=NO_WINDOW).stdout
    return sorted(set(re.findall(r"\\\\\.\\USBPcap\d+", listing)))


def find(names: list[Name], seconds: float = 8.0, program: Path = RECORDER) -> tuple[Recorder, Name]:
    """The recorder on the hub that has one of these wheels. Raises OSError if there is none."""
    if not program.exists():
        raise OSError("USBPcap isn't installed")
    started = [Recorder(hub, program) for hub in hubs(program)]
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            for recorder in started:
                for name in names:
                    if recorder.ear.knows(name):
                        started.remove(recorder)
                        return recorder, name
            time.sleep(0.1)
        raise OSError("USBPcap doesn't see the wheel. Restart the PC once after installing it")
    finally:
        for recorder in started:
            recorder.stop()
