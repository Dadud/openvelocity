"""The way to the real screen, with a made-up computer and the made-up wheel of test_package.py. Nothing here can reach a device."""
from dataclasses import replace
import json

import pytest
from test_package import Fake, steps
from test_real_link import OURS_USB, STOCK_USB

from openvelocity import installer, real_link, screen_update
from openvelocity.installer import InstallError
from openvelocity.screen_update import ASK, BLOCK, LENGTH, RESTART, Gate, ScreenError, Step, Writer, keep, pieces


class Bus:
    """Windows with one wheel, whose screen is `Fake`. Its other reports come in between."""

    def __init__(self, usb=STOCK_USB):
        self.screen, self.usb, self.clock, self.tuner, self.deaf, self.away, self.opened = Fake(), usb, 0.0, False, False, 0, 0

    def devices(self):
        if self.screen.restarts and self.away < 8:   # it restarts by itself
            self.away += 1
            return []
        return [(self.usb, "wheel")]

    def open(self, path, alone):
        assert path == "wheel" and not alone
        self.opened += 1
        return self

    def write(self, packet):
        self.away = 0
        try:
            self.screen.send(packet)
        except ConnectionError as exc:
            raise OSError("gone") from exc

    def next_message(self, name, seconds):
        assert name == (0x10F5, 0x7077)
        self.clock += min(seconds, 0.01)
        if self.screen.replies and round(self.clock * 100) % 3 == 0:
            return self.screen.replies.pop(0)
        return b"\x01" + bytes(56)

    def close(self): pass
    def stop(self): pass
    def hears(self, usb): return not self.deaf
    def tuner_is_open(self): return self.tuner
    def wait(self, seconds): self.clock += seconds
    def now(self): return self.clock


@pytest.fixture(autouse=True)
def approved(monkeypatch):
    monkeypatch.setattr(screen_update, "APPROVED", {s.name: s.fingerprint for s in steps()})


def press(question):
    return question.split('"')[1]


def test_both_steps_reach_the_screen_and_the_pages_wait_for_the_pictures(tmp_path):
    bus, note, said = Bus(), tmp_path / "screen.json", []
    link = real_link.ScreenLink(bus, True)
    with pytest.raises(InstallError, match="pictures first"):
        real_link.write_screen(link, "pages", steps(), note, press, said.append)
    assert bus.screen.n == 0
    assert real_link.write_screen(link, "pictures", steps(), note, press, said.append) == 0
    assert bus.screen.holds(steps()[0]) and set(bus.screen.memory) == {384, 385, 386} and "Nothing on it may have changed" in said[-1]
    bus.screen.restarts = 0
    assert real_link.write_screen(link, "pages", steps(), note, press, said.append) == 0
    assert bus.screen.holds(steps()[1]) and bus.screen.restarts == 1


def test_a_power_cut_leaves_no_note(tmp_path):
    bus, note = Bus(), tmp_path / "screen.json"
    bus.screen.faults = {300: "power cut"}
    with pytest.raises(ScreenError, match="Part Two"):
        real_link.write_screen(real_link.ScreenLink(bus, True), "pictures", steps(), note, press, lambda _: None)
    assert not note.exists()


@pytest.mark.parametrize("change,says", [
    (lambda b: setattr(b, "usb", OURS_USB), "run stock"), (lambda b: setattr(b, "usb", replace(STOCK_USB, release=0x0193)), "run stock"),
    (lambda b: setattr(b, "deaf", True), "doesn't hear"), (lambda b: setattr(b, "tuner", True), "Tuner is open")])
def test_nothing_is_sent_unless_all_is_as_it_should_be(tmp_path, change, says):
    bus = Bus()
    bus.feature = lambda *a: None
    change(bus)
    with pytest.raises((InstallError, ScreenError), match=says):
        real_link.write_screen(real_link.ScreenLink(bus, True), "pictures", steps(), tmp_path / "n", press, lambda _: None)
    assert not bus.screen.n and not bus.opened


def test_only_with_a_yes_and_only_the_approved_files(tmp_path):
    bus = Bus()
    assert real_link.write_screen(real_link.ScreenLink(bus, False), "pictures", steps(), tmp_path / "n", press, lambda _: None) == 0
    assert real_link.write_screen(real_link.ScreenLink(bus, True), "pictures", steps(), tmp_path / "n", lambda _: "no", lambda _: None) == 1
    with pytest.raises(InstallError, match="dry run"):
        real_link.ScreenLink(bus).arm(steps()[0], 386)
    other = Step.of("pictures", 48, b"something else")
    with pytest.raises(ScreenError, match="made for"):
        Writer(real_link.ScreenLink(bus, True), (other, steps()[1]))
    with pytest.raises(InstallError, match="made for"):
        real_link.ScreenLink(bus, True).arm(other, 386)
    assert not bus.screen.n


def full(message):
    return message.ljust(LENGTH, b"\0")


def test_the_gate_lets_only_the_plan_through():
    step = steps()[0]
    one, two = pieces(step.blocks[0]), pieces(step.blocks[1])

    def go(*messages):
        gate = Gate(step, 386)
        for m in messages:
            gate.check(full(m))
        return gate

    whole = [keep(386), ASK, *one, keep(384), ASK, keep(384), ASK, *one, keep(384), *two, keep(385), ASK, RESTART]
    go(*whole)
    for bad in ([*one[:5], ASK], [*one[:5], keep(384)], [one[1]], [*one, keep(385)], [*one, keep(112)], [keep(384)], [RESTART],
                [*one, keep(384), RESTART], [*one, keep(384), keep(386)], [b"\x24\x07\x5a\xa5\x04\x83\x00\xab\x01"], [b"\x67\x64\x01"],
                [*whole, ASK], [one[0][:-1] + b"\xee"]):
        with pytest.raises(ScreenError, match="plan"):
            go(*bad)


def test_the_gate_takes_only_our_places():
    for step, spare in ((Step.of("x", 16, b"ab"), 386), (Step.of("x", 22, b"ab"), 386), (steps()[0], 112 + 16), (steps()[0], 384),
                        (Step.of("x", 14, bytes(BLOCK * 8 + 2)), 386)):
        with pytest.raises(ScreenError, match="isn't ours"):
            Gate(step, spare)


def test_the_command_runs_one_step(monkeypatch, tmp_path):
    bus = Bus()
    bus.listen = lambda names: names[0]
    person = type("P", (), {"_say": lambda s, t: None, "_ask": lambda s, q: press(q), "_watch": lambda s, link: None})()
    monkeypatch.setattr(real_link, "WindowsBus", lambda: bus)
    monkeypatch.setattr(real_link, "tuner_is_open", lambda: False)
    monkeypatch.setattr(real_link.package, "read", lambda _: type("K", (), {"screen": lambda s, a, b: steps()})())
    monkeypatch.setattr(installer, "load_screen_files", lambda _: (b"", b""))
    (tmp_path / "x.ovfw").write_bytes(b"")
    command = ["ours", str(tmp_path / "x.ovfw"), "--stock", "s", "--write", "--notes", str(tmp_path), "--part"]
    assert real_link.main([*command, "screen-pages"], person) == 1 and not bus.screen.n
    assert real_link.main([*command, "screen-pictures"], person) == 0 and bus.screen.holds(steps()[0])
    assert json.loads((tmp_path / installer.SCREEN_NOTE).read_text())["pictures"] == steps()[0].fingerprint
    with pytest.raises(SystemExit):
        real_link.main(["stock", *command[1:], "screen-pages"], person)
