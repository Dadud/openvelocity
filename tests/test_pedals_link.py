"""The connection for real pedals, on made-up ones. With the maker's own loader: python -m openvelocity.vwheel.pedals_install."""
from dataclasses import replace

import pytest
from test_installer import PACKAGE, PROGRAM, made_up
from test_real_link import OURS_USB, STOCK_USB

from openvelocity import installer, real_link
from openvelocity.identity import PEDALS, PEDALS_ID, STOCK_VENDOR, Firmware, NotOurs, Usb, recognise_pedals
from openvelocity.installer import OURS, STOCK, InstallError, PedalsInstaller, fingerprint, pedals_plan
from openvelocity.real_link import ENTER_PEDALS, PEDALS_UPDATE_USB, UPDATE_MODE_USB, Gate, PedalsLink, RealLink, run, sentence
from openvelocity.updater_sim import ANSWER, BLOCK_DATA, FINISH_PACKET, unfilled

NAME = Firmware((0, 1, 3), True, settings_format=0, stock=0x0104, board=PEDALS).encode()
STOCK_PEDALS = made_up(2, 2400)
STOCK_PEDALS_USB = Usb(STOCK_VENDOR, 0x7079, 0x0104, 1, 4, 10, 63, 0)
OUR_PEDALS_USB = Usb(*PEDALS_ID, 0x0013, 1, 4, 64, 64, 33)


def with_name(name: bytes) -> bytes:
    body = made_up(1, 1200)[:400] + name + made_up(1, 1200)[400 + len(name):-4]
    total = 0x811C9DC5
    for i in range(0, len(body), 4):
        total = (total ^ int.from_bytes(body[i:i + 4], "little")) * 0x01000193 & 0xFFFFFFFF
    return body + total.to_bytes(4, "little")


OURS_PEDALS = with_name(NAME)


@pytest.fixture
def approved(monkeypatch):
    monkeypatch.setattr(installer, "PEDALS_APPROVED", {"stock": fingerprint(STOCK_PEDALS), "ours": fingerprint(OURS_PEDALS)})


class FakePedals:
    """A loader that puts each block where its number says, and starts whatever is there after "finish"."""

    def __init__(self):
        self.flash, self.updating, self.out, self.queue, self.clock = bytearray(STOCK_PEDALS), False, [], [], 0.0
        self.lose, self.mute, self.others, self.boot_usb, self.stock_usb = set(), set(), [], PEDALS_UPDATE_USB, STOCK_PEDALS_USB
        self.deaf = False

    def runs(self, program):
        return not self.updating and self.flash.startswith(program)

    def devices(self):
        usb = self.boot_usb if self.updating else OUR_PEDALS_USB if self.runs(OURS_PEDALS) else self.stock_usb
        return [(usb, usb.product), *self.others]

    def open(self, path, alone):
        assert alone == self.updating
        return self

    def write(self, report):
        number, packet = len(self.out), unfilled(report)
        self.out.append(report)
        assert len(report) == self.devices()[0][0].output_length
        if not self.updating:
            assert report.rstrip(b"\0") == ENTER_PEDALS
            self.updating = True
            return
        if number in self.lose:
            return
        if packet == FINISH_PACKET:
            self.updating = False
            return
        if packet == b"\x01\x81\x00":
            self.flash[:] = b"\xff" * 0x20000
        else:
            at = int.from_bytes(packet[3:5], "little") * BLOCK_DATA
            self.flash[at:at + BLOCK_DATA] = packet[5:5 + BLOCK_DATA]
        if number not in self.mute:
            self.queue.append(ANSWER)

    def read(self, seconds):
        if self.queue:
            return self.queue.pop(0)
        self.clock += seconds
        return None

    def close(self):
        pass

    def feature(self, path, report, length):
        return NAME.ljust(length, b"\0")

    def hears(self, usb):
        return not self.deaf

    def tuner_is_open(self):
        return False

    def wait(self, seconds):
        self.clock += seconds

    def now(self):
        return self.clock


def go(bus, tmp_path, action, write=True, typed=None, said=None):
    goal = {"ours": OURS, "stock": STOCK}.get(action, OURS)
    return run(PedalsLink(bus, write), action, OURS_PEDALS, STOCK_PEDALS, tmp_path / "pedals.json",
               lambda _: sentence(goal, "pedals") if typed is None else typed, (said if said is not None else []).append)


def test_ours_goes_on_and_stock_comes_back(tmp_path, approved):
    bus = FakePedals()
    for action, program in (("ours", OURS_PEDALS), ("stock", STOCK_PEDALS)):
        bus.out.clear()
        assert go(bus, tmp_path, action) == 0 and bus.runs(program)
        assert [unfilled(r) for r in bus.out[1:]] == pedals_plan(program)
        assert not (tmp_path / "pedals.json").exists()


@pytest.mark.parametrize("how", [{"write": False}, {"typed": "write OpenVelocity to my wheel"}, {"typed": ""}])
def test_nothing_leaves_without_both_write_and_the_sentence_for_the_pedals(tmp_path, approved, how):
    bus = FakePedals()
    go(bus, tmp_path, "ours", **how)
    go(bus, tmp_path, "look")
    assert bus.out == []


@pytest.mark.parametrize("kind", ["lose", "mute"])
def test_a_missing_answer_starts_over(tmp_path, approved, kind):
    bus = FakePedals()
    getattr(bus, kind).add(5)
    assert go(bus, tmp_path, "ours") == 0 and bus.runs(OURS_PEDALS) and len(bus.out) == 1 + 5 + len(pedals_plan(OURS_PEDALS))


def test_pedals_that_never_answer_never_get_finish(tmp_path, approved):
    bus = FakePedals()
    bus.mute = set(range(999))
    with pytest.raises(InstallError, match="never answered"):
        go(bus, tmp_path, "ours")
    assert FINISH_PACKET not in [unfilled(r) for r in bus.out]


def test_it_erases_nothing_when_deaf(tmp_path, approved):
    bus = FakePedals()
    bus.deaf = True
    with pytest.raises(InstallError, match="Nothing was sent"):
        go(bus, tmp_path, "ours")
    assert bus.out == []


@pytest.mark.parametrize("usb", [STOCK_USB, OURS_USB, UPDATE_MODE_USB, replace(UPDATE_MODE_USB, release=3), replace(PEDALS_UPDATE_USB, release=4),
                                 replace(PEDALS_UPDATE_USB, input_length=65), replace(STOCK_PEDALS_USB, release=0x0103),
                                 replace(STOCK_PEDALS_USB, output_length=64), replace(OUR_PEDALS_USB, output_length=63)])
def test_a_wheel_or_unknown_pedals_get_nothing(tmp_path, approved, usb):
    """The wheel's update mode takes the very same messages, for its main chip. So the wrong one must never be found."""
    bus = FakePedals()
    bus.devices = lambda: [(usb, "x")]
    with pytest.raises(InstallError):
        go(bus, tmp_path, "ours")
    assert bus.out == []


@pytest.mark.parametrize("usb", [STOCK_PEDALS_USB, OUR_PEDALS_USB, PEDALS_UPDATE_USB])
def test_the_wheels_connection_never_finds_pedals(usb):
    bus = FakePedals()
    bus.devices = lambda: [(usb, "x")]
    assert RealLink(bus, True)._find() is None and not {(usb.vendor, usb.product)} & set(real_link.WHEELS)


def test_two_sets_of_pedals_stop_it(tmp_path, approved):
    bus = FakePedals()
    bus.others = [(STOCK_PEDALS_USB, "second")]
    with pytest.raises(InstallError, match="2 sets"):
        go(bus, tmp_path, "ours")
    assert bus.out == []


def test_only_the_approved_files(tmp_path, approved, monkeypatch):
    bus = FakePedals()
    for stock, ours in ((STOCK_PEDALS[:-1] + b"?", OURS_PEDALS), (STOCK_PEDALS, PROGRAM), (PACKAGE.data, OURS_PEDALS), (STOCK_PEDALS, with_name(
            Firmware((0, 1, 4), True, 0, 0x0104, PEDALS).encode()))):
        with pytest.raises(InstallError):
            PedalsInstaller(PedalsLink(bus, True), stock, ours, tmp_path / "pedals.json")
    wheels = with_name(Firmware((0, 1, 3), True).encode())                       # approved by mistake: still not for pedals
    monkeypatch.setitem(installer.PEDALS_APPROVED, "ours", fingerprint(wheels))
    with pytest.raises(InstallError, match="wasn't made for the pedals"):
        PedalsInstaller(PedalsLink(bus, True), STOCK_PEDALS, wheels, tmp_path / "pedals.json")


def test_the_plan_passes_the_gate_and_holds_the_whole_program():
    plan = pedals_plan(OURS_PEDALS)
    Gate(plan)
    assert b"".join(p[5:5 + BLOCK_DATA] for p in plan[1:-1])[:len(OURS_PEDALS)] == OURS_PEDALS


def test_recognising_our_pedals():
    assert str(recognise_pedals(OUR_PEDALS_USB, lambda: NAME)).startswith("OpenVelocity 0.1.3")
    wheels = Firmware((0, 1, 3), True).encode()
    for usb, name in ((OURS_USB, NAME), (OUR_PEDALS_USB, wheels), (replace(OUR_PEDALS_USB, release=0x12), NAME), (OUR_PEDALS_USB, None)):
        with pytest.raises(NotOurs):
            recognise_pedals(usb, lambda: name)


def test_windows_looks_for_one_or_the_other():
    assert not set(real_link.PEDAL_SETS) & set(real_link.WHEELS) and PEDALS_ID in real_link.PEDAL_SETS
