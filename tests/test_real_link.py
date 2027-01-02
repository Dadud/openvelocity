"""The connection for a real wheel, on a made-up one. Nothing here can reach a device: the Windows part only sees a file."""
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_cable import HEAD, record, says
from test_installer import PACKAGE, PROGRAM
from test_usb_capture import usbpcap

from openvelocity import cable, fwpatch, identity, installer, real_link, settings
from openvelocity.identity import STOCK_VENDOR, TEST_ID, Firmware, Usb
from openvelocity.installer import OURS, STOCK, InstallError, fingerprint
from openvelocity.real_link import UPDATE_MODE_USB, Gate, RealLink, run, sentence
from openvelocity.updater_sim import (ANSWER, ENTER_BOOT_PACKET, ERASED, FINISH_PACKET, MAIN, MOTOR, PANEL, RADIO, BootDevice,
                                      answer, boot_packet_block, boot_packet_erase, safe_plan, stock_plan,
                                      unfilled, with_main)

STOCK_USB = Usb(STOCK_VENDOR, 0x7077, 0x0192, 1, 4, 57, 64, 5)
OURS_USB = Usb(*TEST_ID, 0x0010, 1, 4, 57, 64, 113)


@pytest.fixture(autouse=True)
def approved(monkeypatch):
    monkeypatch.setattr(installer, "APPROVED", {"stock": fingerprint(PACKAGE.data), "ours": fingerprint(PROGRAM)})


class FakeBus:
    def __init__(self):
        self.device = BootDevice(PACKAGE, self_check=(PROGRAM,))
        self.device.unlock_armed = True
        self.clock, self.out, self.queue, self.others, self.erased, self.deaf = 0.0, [], [], [], answer(ERASED), ()
        self.lose, self.mute, self.reply = set(), set(), ANSWER
        self.looks, self.tuner_from = 0, None  # the stock Tuner is open from this look on
        self.stock_usb, self.boot_usb, self.path, self.taken = STOCK_USB, UPDATE_MODE_USB, "", 0

    def devices(self):
        d = self.device
        usb = self.boot_usb if d.state == "boot" else OURS_USB if d.flash[MAIN].startswith(PROGRAM) else self.stock_usb
        return ([(usb, usb.product)] if d.connected else []) + self.others

    def open(self, path, alone):
        assert alone == (path == 0x7078)
        if alone and self.taken:
            self.taken -= 1
            raise PermissionError(32, "another program is using the wheel")
        self.path = path
        return self

    def write(self, report):
        number = len(self.out)
        self.out.append(report)
        assert len(report) == (63 if self.path == 0x7078 else 64)
        if self.path != 0x7078:
            assert report == ENTER_BOOT_PACKET.ljust(64, b"\0")
            report = ENTER_BOOT_PACKET
            self.device.unlock_armed = True
        if number in self.lose:
            return
        if self.device.feed(unfilled(report)) and number not in self.mute:
            self.queue += [self.reply] + ([self.erased] if unfilled(report) in [boot_packet_erase(t) for t in (RADIO, PANEL, MAIN)] and self.erased else [])

    def read(self, seconds):
        if self.queue:
            return self.queue.pop(0)
        self.clock += seconds
        return None

    def close(self):
        pass

    def feature(self, path, report, length):
        return Firmware((0, 1, 0), True).encode().ljust(length, b"\0")

    def hears(self, usb):
        return usb.product not in self.deaf

    def tuner_is_open(self):
        self.looks += 1
        return self.tuner_from is not None and self.looks > self.tuner_from

    def wait(self, seconds):
        self.clock += seconds

    def now(self):
        return self.clock


def go(bus, tmp_path, action, write=True, typed=None, said=None):
    goal = real_link.GOALS.get(action, OURS)
    return run(RealLink(bus, write), action, PROGRAM, PACKAGE, tmp_path / "update.json",
               lambda _: sentence(goal) if typed is None else typed, (said if said is not None else []).append)


def main_only(bus):
    assert bus.device.touched <= {MAIN}
    return [unfilled(r) for r in bus.out]


def test_the_three_steps(tmp_path):
    bus = FakeBus()
    for action in ("stock", "ours", "stock"):
        bus.out.clear()
        assert go(bus, tmp_path, action) == 0
        plan = safe_plan(PACKAGE if action == "stock" else with_main(PACKAGE, PROGRAM), PACKAGE, (MAIN,))
        assert main_only(bus)[1:] == plan, "one message for update mode, then the plan"
        assert bool(bus.device.flash[MAIN].startswith(PROGRAM)) == (action == "ours")
    assert bus.device.runs(PACKAGE) and not (tmp_path / "update.json").exists() and (tmp_path / "report.json").exists()


@pytest.mark.parametrize("how", [{"write": False}, {"typed": "yes"}, {"typed": ""}])
@pytest.mark.parametrize("action", ["stock", "ours"])
def test_nothing_leaves_without_both_write_and_the_sentence(tmp_path, action, how):
    bus, said = FakeBus(), []
    assert go(bus, tmp_path, action, said=said, **how) == int("typed" in how)
    assert go(bus, tmp_path, "look") == 0
    assert bus.out == [] and "Nothing was sent." in said[-1] and bus.device.state == "normal"


def test_a_dry_link_sends_nothing_even_when_told_to(tmp_path):
    bus = FakeBus()
    link = RealLink(bus)
    for act in (lambda: link.arm(safe_plan(PACKAGE, PACKAGE, (MAIN,))), link.enter, lambda: link.send(boot_packet_erase(MAIN))):
        with pytest.raises(InstallError):
            act()
    assert bus.out == []


PLAN = safe_plan(PACKAGE, PACKAGE, (MAIN,))


@pytest.mark.parametrize("plan", [
    stock_plan(PACKAGE), safe_plan(PACKAGE, PACKAGE, (PANEL, MAIN)), safe_plan(PACKAGE, PACKAGE, (MAIN,), first_block_last=True),
    PLAN[:-1], PLAN[1:], PLAN[:5] + PLAN[6:], [*PLAN[:5], boot_packet_block(MOTOR, 4, b"x"), *PLAN[6:]], [PLAN[0], PLAN[-1]],
    [boot_packet_erase(MOTOR), *PLAN[1:]], []])
def test_the_gate_takes_no_other_plan(plan):
    with pytest.raises(InstallError):
        Gate(plan)


@pytest.mark.parametrize("bad", [PLAN[3], PLAN[1], FINISH_PACKET, ENTER_BOOT_PACKET, boot_packet_erase(RADIO), boot_packet_erase(PANEL),
                                 boot_packet_block(MOTOR, 1, b"x"), PLAN[2][:20] + b"\0\1" + PLAN[2][22:], b"", b"\x67\x41\xe0"])
def test_the_gate_stops_at_anything_out_of_order_and_stays_shut(bad):
    gate = Gate(PLAN)
    gate.check(PLAN[0])
    gate.check(PLAN[1])
    for packet in (bad, PLAN[2]):
        with pytest.raises(InstallError):
            gate.check(packet)


def test_after_a_gap_only_a_new_start_gets_through_and_only_three_in_all():
    gate = Gate(PLAN)
    for _ in range(3):
        gate.check(PLAN[0])
        gate.gap = True
    with pytest.raises(InstallError):
        gate.check(PLAN[0])
    gate = Gate(PLAN)
    gate.check(PLAN[0])
    gate.gap = True
    with pytest.raises(InstallError):
        gate.check(PLAN[1])


@pytest.mark.parametrize("kind", ["lose", "mute"])
def test_a_missing_answer_starts_over(tmp_path, kind):
    for at in (1, 2, 9, len(PLAN) - 1):
        bus = FakeBus()
        setattr(bus, kind, {at})
        assert go(bus, tmp_path, "stock") == 0
        sent = main_only(bus)
        assert sent[at + 1] == PLAN[0] and sent.count(FINISH_PACKET) == 1 and bus.device.runs(PACKAGE)


@pytest.mark.parametrize("reply,says", [(answer(0xFE), "refused"), (b"\x01\x80\x00", "never answered"),
                                        (None, "never answered")])
def test_a_wheel_that_says_no_or_nothing_never_gets_finish(tmp_path, reply, says):
    bus = FakeBus()
    bus.reply, bus.mute = reply or ANSWER, set() if reply else set(range(99))
    with pytest.raises(InstallError, match=says):
        go(bus, tmp_path, "ours")
    assert FINISH_PACKET not in main_only(bus) and len(bus.out) == (2 if says == "refused" else 4)


def test_a_refusal_says_what_was_refused_and_if_the_tuner_is_open(tmp_path):
    bus = FakeBus()
    bus.reply, bus.tuner_from = answer(0xFE), 2
    with pytest.raises(InstallError, match=r"Tuner is open and may have cut in.*the erase for the main chip \(answer fe\)"):
        go(bus, tmp_path, "ours")
    assert [real_link._named(p) for p in (b"\x01\xc1\x00", b"\x01\xb0\x38\x05\x01" + bytes(56))] == [
        "the erase for the radio", "block 261 for the panel"]


@pytest.mark.parametrize("looks,sent", [(0, 0), (1, 1)])
def test_a_tuner_opened_during_the_run_stops_it_before_an_erase(tmp_path, looks, sent):
    bus = FakeBus()
    bus.tuner_from = looks
    with pytest.raises(InstallError, match="Tuner is open"):
        go(bus, tmp_path, "ours")
    assert len(bus.out) == sent and bus.device.flash[MAIN].startswith(PACKAGE.part(MAIN))  # at most update mode was asked for


def test_an_old_answer_does_not_count(tmp_path):
    bus = FakeBus()
    bus.queue, bus.mute = [ANSWER, answer(ERASED)], {1}
    assert go(bus, tmp_path, "stock") == 0
    assert main_only(bus)[1:3] == [PLAN[0], PLAN[0]]


def test_no_block_before_the_wheel_says_its_erase_is_done(tmp_path):
    bus = FakeBus()
    bus.erased = None
    with pytest.raises(InstallError, match="keeps missing|never answered"):
        go(bus, tmp_path, "ours")
    assert main_only(bus)[1:] == [PLAN[0]] * 3
    bus = FakeBus()
    bus.reply = bus.erased       # only the second answer, and after a block it means nothing good
    with pytest.raises(InstallError):
        go(bus, tmp_path, "stock")
    assert set(main_only(bus)[1:]) == {PLAN[0]}


def test_an_erased_answer_says_nothing_about_a_block(tmp_path):
    bus = FakeBus()
    link = RealLink(bus, True)
    link.arm(PLAN)
    link.enter()
    assert link.send(PLAN[0])
    bus.reply = bus.erased
    assert not link.send(PLAN[1])


@pytest.mark.parametrize("deaf,sent", [(0x7077, 0), (0x7078, 1)])
def test_a_tool_that_can_not_hear_the_wheel_erases_nothing(tmp_path, deaf, sent):
    bus = FakeBus()
    bus.deaf = (deaf,)
    with pytest.raises(InstallError, match="doesn't hear"):
        go(bus, tmp_path, "ours")
    assert len(bus.out) == sent and not bus.device.touched


@pytest.mark.parametrize("change", [
    {"others": [(STOCK_USB, 1)]}, {"others": [(UPDATE_MODE_USB, 1)]}, {"others": [(OURS_USB, 1)]},
    {"others": [(replace(STOCK_USB, product=0x7092), 1)]}, {"stock_usb": replace(STOCK_USB, product=0x7093)},
    {"stock_usb": replace(STOCK_USB, release=0x0178)}, {"stock_usb": replace(STOCK_USB, output_length=65)},
    {"stock_usb": replace(OURS_USB, feature_length=5)}])
def test_any_other_wheel_or_a_second_one_is_left_alone(tmp_path, change):
    bus = FakeBus()
    vars(bus).update(change)
    with pytest.raises(InstallError):
        go(bus, tmp_path, "stock")
    assert bus.out == [] and not (tmp_path / "update.json").exists()


@pytest.mark.parametrize("change", [{"release": 0x0033}, {"output_length": 64}, {"input_length": 64}])
def test_an_update_mode_we_never_saw_gets_nothing(tmp_path, change):
    bus = FakeBus()
    bus.boot_usb = replace(UPDATE_MODE_USB, **change)
    with pytest.raises(InstallError, match="isn't the one"):
        go(bus, tmp_path, "ours")
    assert [unfilled(r)[:2] for r in bus.out] == [ENTER_BOOT_PACKET], "only the request for update mode, nothing erased"


def test_update_mode_for_an_xbox_says_which_button_to_hold(tmp_path):
    bus = FakeBus()
    bus.device.state = "boot"
    bus.boot_usb = replace(UPDATE_MODE_USB, usage_page=1, usage=0, input_length=0, output_length=0)   # EV-349
    with pytest.raises(InstallError, match="only View .two squares, not Menu"):
        go(bus, tmp_path, "stock")
    assert bus.out == []


def test_other_parts_of_the_same_wheel_are_not_a_second_wheel(tmp_path):
    bus = FakeBus()
    bus.others = [(Usb(*TEST_ID, 0x0010, 12, 1, 2, 0, 0), 8), (Usb(*TEST_ID, 0x0100, 0xFF00, 1, 64, 64, 0), 9)]
    assert go(bus, tmp_path, "ours") == 0


def test_another_program_using_the_wheel(tmp_path):
    bus = FakeBus()
    bus.taken = 3
    assert go(bus, tmp_path, "stock") == 0
    bus.taken = 99
    with pytest.raises(InstallError, match="another program.*Nothing was erased"):
        go(bus, tmp_path, "stock")
    assert bus.out[-1][:2] == ENTER_BOOT_PACKET


def test_only_the_approved_files(tmp_path, monkeypatch):
    monkeypatch.setitem(installer.APPROVED, "ours", "0" * 64)
    with pytest.raises(InstallError, match="approved"):
        go(FakeBus(), tmp_path, "stock")
    monkeypatch.setattr(installer, "APPROVED", {"stock": "0" * 64, "ours": fingerprint(PROGRAM)})
    with pytest.raises(InstallError, match="approved"):
        go(FakeBus(), tmp_path, "ours")


def test_the_command_refuses_write_without_a_person(tmp_path, capsys):
    assert real_link.main(["ours", str(tmp_path / "x"), "--write"]) == 1  # pytest has no keyboard
    assert "person at the keyboard" in capsys.readouterr().err


def test_an_open_tuner_is_noticed():
    assert real_link.tuner_is_open('"VelocityOneTuner.exe","4242","Console","1","90,000 K"')
    assert real_link.tuner_is_open('"App.exe","4242","90,000 K","TurtleBeachInc.TurtleBeachVelocityOneTuner_1.0.0.0_x64__x"')
    assert not real_link.tuner_is_open('"explorer.exe","1","Console","1","90,000 K"')


@pytest.mark.skipif(sys.platform == "win32", reason="Windows is where it works")
def test_only_windows():
    with pytest.raises(InstallError, match="Windows"):
        real_link.WindowsBus()


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_the_windows_part_on_an_ordinary_file(tmp_path):
    """The same calls that reach a wheel, with a file in its place."""
    file = tmp_path / "wheel"
    file.write_bytes(bytes(63))
    pipe = real_link.WindowsPipe(str(file), True)
    with pytest.raises(PermissionError, match="another program"):
        real_link.WindowsPipe(str(file), True)
    pipe.write(PLAN[1][:63])
    assert pipe.read(1) == PLAN[1][:9]
    pipe.close()
    assert file.read_bytes() == PLAN[1][:63]
    with pytest.raises(OSError):
        real_link.WindowsPipe(str(tmp_path / "gone"), True)
    bus = real_link.WindowsBus()
    assert all(usb.vendor != STOCK_VENDOR for usb, _ in bus.devices()) and not real_link.tuner_is_open()


def test_messages_go_no_faster_than_the_stock_tuner_sends_them(tmp_path):
    bus, times = FakeBus(), []
    link = RealLink(bus, True)
    link.arm(PLAN)
    link.enter()
    for packet in PLAN[:20]:
        assert link.send(packet)
        times.append(link.sent)
    assert min(b - a for a, b in zip(times, times[1:])) >= 0.03 - 1e-9


@pytest.mark.parametrize("product,turns", [(1, True), (1, False), (0x7078, False)])
def test_a_still_wheel_is_asked_to_say_something(monkeypatch, capsys, product, turns):
    """Our program sends nothing while nothing changes, and it must still be possible to go back to stock."""
    usb = UPDATE_MODE_USB if product == 0x7078 else OURS_USB
    name, clock = (usb.vendor, usb.product), [0.0]
    ear = SimpleNamespace(knows=lambda n: n == name, count={name: 0}, named=set())

    def sleep(seconds):
        clock[0] += seconds
        ear.count[name] = int(turns and clock[0] > 5)
    monkeypatch.setattr(real_link.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(real_link.time, "sleep", sleep)
    bus = object.__new__(real_link.WindowsBus)
    bus.recorder = SimpleNamespace(ear=ear)
    bus.devices = lambda: [(usb, "p")]
    bus.feature = lambda *_: None
    assert bus.hears(usb) is (turns or product == 0x7078)
    assert ("Turn the rim" in capsys.readouterr().out) is (product != 0x7078)


@pytest.mark.parametrize("number", [TEST_ID, (STOCK_VENDOR, 0x7077)])
def test_our_silent_wheel_is_asked_for_its_name(monkeypatch, number):
    """On 2027-01-02 an update stopped here: nobody turned the rim, and the request to do so had nowhere to appear (EV-394)."""
    usb = OURS_USB if number == TEST_ID else replace(OURS_USB, vendor=number[0], product=number[1], feature_length=1 + settings.SIZE)
    bus, ear, asked, said = object.__new__(real_link.WindowsBus), cable.Ear(), [], []
    ear.feed(HEAD + says(5, *number))
    monkeypatch.setattr(real_link.time, "sleep", lambda _: None)
    bus.recorder, bus.devices, bus.say = SimpleNamespace(ear=ear), lambda: [(usb, "p")], said.append

    def feature(path, report, length):
        asked.append((path, report))
        ear.feed(record(usbpcap(3, 5, 0x80, 2, identity.Firmware((0, 1, 3), True).encode(), completion=True, stage=3)))
    bus.feature = feature
    assert bus.hears(usb) and asked == [("p", identity.REPORT_ID)] and not said


def test_requests_to_the_person_go_where_they_look(monkeypatch, tmp_path):
    made = []

    class Bus(FakeBus):
        def __init__(self, part="wheel"):
            super().__init__()
            made.append(self)

        def listen(self, names):
            self.say("Turn the rim a little.")
            raise InstallError("enough")

        def stop(self):
            pass
    person, program = SimpleNamespace(_say=lambda _: None, _watch=lambda _: None, _ask=None), tmp_path / "x.ovfw"
    monkeypatch.setattr(real_link, "WindowsBus", Bus)
    monkeypatch.setattr(real_link, "tuner_is_open", lambda: False)
    monkeypatch.setattr(installer, "load_stock_file", lambda _: PACKAGE)
    monkeypatch.setattr(real_link.package, "main_program", lambda _: PROGRAM)
    assert real_link.main(["ours", str(program), "--stock", "s", "--write", "--notes", str(tmp_path)], person) == 1
    assert (tmp_path / installer.PROGRESS).read_text().splitlines()[0] == "Turn the rim a little."


@pytest.fixture
def marked(monkeypatch):
    """A made-up mark for the made-up package."""
    at = 0x48000 + 0x200
    new = bytes([PACKAGE.data[at] ^ 1])
    patch = fwpatch.Patch("test", "test", fingerprint(PACKAGE.data), 4,
                          (fwpatch.Edit(0x08010200, new, fingerprint(PACKAGE.data[at:at + 1]), "test"),))
    data = PACKAGE.data[:at] + new + PACKAGE.data[at + 1:]
    monkeypatch.setattr(installer, "MARK", patch)
    monkeypatch.setitem(installer.APPROVED, "marked", fingerprint(data))
    return type(PACKAGE)(data).part(MAIN)


def test_stock_with_a_mark_goes_on_and_stock_comes_back(tmp_path, marked):
    bus, said = FakeBus(), []
    bus.device.known += (marked.ljust(len(bus.device.flash[MAIN]), b"\xff"),)
    assert go(bus, tmp_path, "marked", said=said) == 0
    assert bytes(bus.device.flash[MAIN][:len(marked)]) == marked != PACKAGE.part(MAIN)
    assert said[-1] == "Done. The wheel runs stock that shows V9.92."
    bus.device.unlock_armed = True
    assert go(bus, tmp_path, "stock") == 0 and bus.device.flash[MAIN].startswith(PACKAGE.part(MAIN))


def test_the_mark_has_its_own_sentence_and_its_own_fingerprint(tmp_path, monkeypatch, marked):
    bus = FakeBus()
    assert go(bus, tmp_path, "marked", typed=sentence(installer.STOCK)) == 1 and not bus.out
    monkeypatch.setitem(installer.APPROVED, "marked", "0" * 64)
    for action in ("marked", "stock", "ours"):
        with pytest.raises(InstallError, match="approved"):
            go(bus, tmp_path, action)
    assert not bus.out


def test_no_mark_for_any_other_stock_file(tmp_path):
    bus = FakeBus()
    with pytest.raises(InstallError, match="written for"):
        go(bus, tmp_path, "marked")
    assert not bus.out


def test_the_mark_is_one_figure():
    (edit,) = installer.MARK.edits
    assert edit.new == bytes((ord("9"), 0x20)) and edit.was == fingerprint(bytes((ord("1"), 0x20)))   # movs r0, #"1"
    assert installer.MARK.part == 4


def test_a_rim_on_its_own_cable_is_only_looked_at():
    stock = Usb(0x11FF, 0xF215, 0x0102, 1, 4, 20, 63, 64)
    told = lambda *usbs: real_link.look_at_rim(SimpleNamespace(devices=lambda: [(u, "p") for u in usbs]))  # noqa: E731
    assert told(stock) == installer.Seen(installer.RUNNING, STOCK, "1.02")
    assert told().state == installer.GONE and told(Usb(0x1209, 2, 0x12, 1, 5, 10, 64, 33)).program == OURS
    loader = told(Usb(0x10F5, 0x9699, 0x0100, 1, 4, 9, 65, 0))
    assert loader.state == installer.UPDATING and "lengths 9 65 0" in loader.build
    names = [set(n) for n in real_link.NAMES.values()]
    assert not names[0] & names[1] and not names[1] & names[2] and not names[0] & names[2]
    rim = object.__new__(real_link.WindowsBus)
    rim.part = "rim"
    with pytest.raises(OSError, match="only looked at"):
        rim.open("x", True)


# -- the control panel ------------------------------------------------------------------------------------

PANEL_PROGRAM = (0x20002000).to_bytes(4, "little") + (0x08010101).to_bytes(4, "little") + bytes(range(256)) * 4


def panel(bus, folder, action, **how):
    goal, said = real_link.GOALS[action], how.pop("said", [])
    return run(RealLink(bus, **how), action, PROGRAM, PACKAGE, folder / "update.json", lambda _: sentence(goal, "panel"), said.append, {"panel": PANEL_PROGRAM})


@pytest.fixture
def stock_runs(monkeypatch):
    monkeypatch.setattr(installer, "PANEL_APPROVED", fingerprint(PANEL_PROGRAM))
    return FakeBus()


def test_the_panel_goes_on_and_back_and_the_main_program_with_it(tmp_path, stock_runs):
    bus, said = stock_runs, []
    for action, wanted in (("ours", PANEL_PROGRAM), ("stock", PACKAGE.part(PANEL))):
        assert go(bus, tmp_path, "stock") == 0    # only from stock
        bus.out.clear()
        assert panel(bus, tmp_path, action, write=True, said=said) == 0
        assert bus.device.flash[PANEL].startswith(wanted) and bus.device.flash[MAIN].startswith(PROGRAM)
    assert bus.device.touched == {PANEL, MAIN} and "green" in "".join(said) and not (tmp_path / "update.json").exists()


@pytest.mark.parametrize("kind", ["lose", "mute"])
def test_a_missing_answer_about_the_panel_starts_over(tmp_path, stock_runs, kind):
    setattr(stock_runs, kind, {4})
    assert panel(stock_runs, tmp_path, "ours", write=True) == 0
    assert stock_runs.device.flash[PANEL].startswith(PANEL_PROGRAM) and stock_runs.device.flash[MAIN].startswith(PROGRAM)


def test_the_panel_only_from_stock_and_only_the_approved_one(tmp_path, stock_runs, monkeypatch):
    """From our main program the real wheel refused the radio twice (EV-397), so nothing may be sent then."""
    other = FakeBus()
    assert go(other, tmp_path, "ours") == 0
    other.out.clear()
    for action in ("ours", "stock"):
        with pytest.raises(InstallError, match="while the wheel runs stock"):
            panel(other, tmp_path, action, write=True)
    assert panel(stock_runs, tmp_path, "ours", write=False) == 0
    monkeypatch.setattr(installer, "PANEL_APPROVED", "0" * 64)
    with pytest.raises(InstallError, match="approved"):
        panel(stock_runs, tmp_path, "ours", write=True)
    assert other.out == [] and stock_runs.out == []


def test_a_wheel_install_cannot_touch_the_panel_and_gets_out_of_an_unfinished_panel_update(tmp_path, stock_runs):
    bus, said = stock_runs, []
    with pytest.raises(InstallError):
        Gate(safe_plan(PACKAGE, PACKAGE, (MAIN,)), (PANEL, MAIN))
    for chips in ((MOTOR, MAIN), (RADIO, MOTOR, PANEL, MAIN), (RADIO, PANEL, MAIN)):
        with pytest.raises(InstallError):
            Gate(stock_plan(PACKAGE), chips)
    bus.mute = set(range(3, 5000))
    with pytest.raises(InstallError, match="keeps missing"):
        panel(bus, tmp_path, "ours", write=True)
    bus.mute = set()
    assert go(bus, tmp_path, "stock", said=said) == 0
    assert "write the panel again" in "".join(said) and bus.device.flash[MAIN].startswith(PACKAGE.part(MAIN))


RADIO_PROGRAM = (0x0040006F).to_bytes(4, "little") + bytes(range(256)) * 5


def test_the_radio_and_panel_go_on_together_and_back_one_by_one(tmp_path, stock_runs, monkeypatch):
    monkeypatch.setattr(installer, "RADIO_APPROVED", fingerprint(RADIO_PROGRAM))
    flash, both = stock_runs.device.flash, {"panel": PANEL_PROGRAM, "radio": RADIO_PROGRAM}

    def go_on(action, *names, part):
        assert go(stock_runs, tmp_path, "stock") == 0
        stock_runs.out.clear()
        return run(RealLink(stock_runs, write=True), action, PROGRAM, PACKAGE, tmp_path / "update.json",
                   lambda _: sentence(real_link.GOALS[action], part), lambda _: None, {n: both[n] for n in names})
    motor = bytes(flash[MOTOR])
    assert go_on("ours", "panel", "radio", part="chips") == 0
    assert flash[RADIO].startswith(RADIO_PROGRAM) and flash[PANEL].startswith(PANEL_PROGRAM) and flash[MAIN].startswith(PROGRAM)
    assert go_on("stock", "radio", part="radio") == 0
    assert flash[RADIO].startswith(PACKAGE.part(RADIO)) and flash[PANEL].startswith(PANEL_PROGRAM)
    assert go_on("stock", "panel", "radio", part="chips") == 0
    assert flash[PANEL].startswith(PACKAGE.part(PANEL)) and flash[MAIN].startswith(PROGRAM)
    assert bytes(flash[MOTOR]) == motor and MOTOR not in stock_runs.device.touched
    monkeypatch.setattr(installer, "RADIO_APPROVED", "0" * 64)
    with pytest.raises(InstallError, match="approved"):
        go_on("ours", "radio", part="radio")
    with pytest.raises(InstallError, match="Only the panel and the radio"):
        installer.ChipsInstaller(RealLink(stock_runs, write=True), PACKAGE, PROGRAM, tmp_path / "n", chips={"motor": RADIO_PROGRAM})
