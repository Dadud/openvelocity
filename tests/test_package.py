"""The one file with everything, and the writer for the screen part. Simulation only."""
import io
import json
from pathlib import Path
import zipfile

import pytest

from openvelocity import dashboard, installer, package, screen_update
from openvelocity.screen_update import ASK, BLOCK, LENGTH, RESTART, Gate, ScreenError, Step, Writer, done, keep, pieces
from openvelocity.updater_sim import PackageError
from test_installer import named as program

pytest.importorskip("PIL.Image")
from PIL import Image  # noqa: E402


def named() -> bytes:
    return program((0, 9, 1))


def library(count=3) -> bytes:
    found = {}
    for i in range(count):
        out = io.BytesIO()
        Image.new("RGB", (40, 30), (i * 20, 0, 90)).save(out, "JPEG", subsampling=0)
        found[i] = out.getvalue(), 40, 30
    return dashboard.encode_library(found)


SHOW = dashboard.encode_show(b"\x14DGUS_2\x10" + bytes(8), [[dashboard.icon_record(0x1000 + i, (0, 0), (0, 1), (0, 1), 16)] for i in range(4)])
START = bytes(0x20000)


def parts(**other) -> dict[str, bytes]:
    page = dashboard.icon_record(0x1400, (5, 5), (0, 2), (0, 2), 48).hex()
    return {"main.bin": named(), "panel.bin": b"panel", "radio.bin": b"radio", "pedals.bin": b"pedals", "rim.bin": b"rim",
            "motor.bin": b"motor", "screen-pictures.icl": library(),
            "screen-pages.json": json.dumps({"always": 0x1F80, "pages": {"2": [page]}}).encode(), **other}


def test_a_package_reads_back_and_is_the_same_every_time():
    data = package.make(parts())
    assert data == package.make(parts())
    found = package.read(data)
    assert found.parts == parts() and found.version == "OpenVelocity 0.9.1 (test build)"


@pytest.mark.parametrize("at", [0.02, 0.3, 0.6, 0.9])
def test_a_damaged_package_is_refused(at):
    data = bytearray(package.make(parts()))
    data[int(len(data) * at)] ^= 1
    with pytest.raises((PackageError, installer.InstallError)):
        package.read(bytes(data))


def test_other_files_and_odd_parts_are_refused():
    for data in (b"", b"PK\x03\x04nothing", named()):
        with pytest.raises(PackageError):
            package.read(data)
    with pytest.raises(PackageError, match="exactly"):
        package.make({**parts(), "loader.bin": b"no"})
    swapped = io.BytesIO(package.make(parts()))
    with zipfile.ZipFile(swapped, "a") as z:
        z.writestr("extra.bin", b"x")
    with pytest.raises(PackageError, match="another version"):
        package.read(swapped.getvalue())


def test_the_install_tool_takes_a_package_or_a_bare_program(tmp_path):
    for name, data in (("a.ovfw", package.make(parts())), ("main.bin", named())):
        (tmp_path / name).write_bytes(data)
        assert package.main_program(tmp_path / name) == named()


def test_the_screen_part_changes_our_pages_only():
    pictures, pages = package.read(package.make(parts())).screen(SHOW, START)
    assert pictures.first == 48 * 8 and pages.first == 14 * 8 and b"".join(pictures.blocks) == library() + b"\xff" * (len(library()) % 2)
    from openvelocity.dgus_catalog import parse_show
    new = parse_show(b"".join(pages.blocks))["pages"]
    assert [p["controls"][0]["vp"] for p in new] == [0x1000, 0x1001, 0x1400, 0x1003]


def test_a_taken_variable_and_missing_pictures_are_noticed():
    taken = bytearray(START)
    taken[2 * 0x1F80] = 1
    with pytest.raises(PackageError, match="variable"):
        package.read(package.make(parts())).screen(SHOW, bytes(taken))
    few = package.make(parts(**{"screen-pictures.icl": library(2)}))
    with pytest.raises(ScreenError, match="aren't there"):
        package.read(few).screen(SHOW, START)


# -- the writer -----------------------------------------------------------------------------------


def test_the_messages_are_the_tuners():
    """Its three templates and its piece, as read from the Tuner (EV-102, EV-356)."""
    assert keep(0x1B8).hex() == "24125aa50f8200aa5a0201b88000002200000000"
    assert ASK.hex() == "24075aa5048300aa01" and RESTART.hex() == "240a5aa50782000455aa5aa5"
    sent = pieces(bytes(range(256)) * 128)
    assert len(sent) == 586 and sent[1][:8].hex() == "243e5aa53b82801c" and sent[1][8:] == bytes(range(56, 112))
    assert sent[-1][:8].hex() == "240e5aa50b82bffc" and all(len(p) <= LENGTH for p in sent)


class Fake:
    """Stock's program and the screen, as simple as they can be: lumps of 240 bytes that ignore the address, and a memory (EV-356)."""
    simulated = True

    def __init__(self, blocks=0x200, stock=True):
        self.size, self.stock, self.n = blocks, stock, 0
        self.faults, self.left, self.at, self.ram = {}, b"", 0, bytearray(BLOCK * 2)
        self.memory, self.restarts, self.replies, self.gone, self.kept, self.gate = {}, 0, [], False, [], None

    def arm(self, step, spare):
        self.gate = Gate(step, spare)

    def stock_runs(self):
        return self.stock

    def back(self):
        return not self.gone

    def send(self, packet):
        if self.gate:
            self.gate.check(packet)
        fault = self.faults.get(self.n)
        self.n += 1
        if fault == "power cut":
            self.gone = True
        if self.gone:
            raise ConnectionError
        if fault == "message lost":
            return
        frame = packet[2:2 + packet[1]]
        at, data = int.from_bytes(frame[4:6], "big"), frame[6:]
        if frame[3] == 0x83:
            if fault != "answer lost":
                self.replies.append(b"\x24\x09" + bytes.fromhex("5aa5068300aa01") + (b"\x5a\x02" if fault == "busy" else b"\0\x02"))
        elif at >= 0x8000:
            self.left += data
            while len(self.left) >= 240:
                self._put(240)
        elif at == 0xAA:
            self.kept.append(int.from_bytes(data[2:4], "big"))
            self._put(len(self.left))
            self.at = 0
            self.memory[int.from_bytes(data[2:4], "big") % self.size] = bytes(self.ram[:BLOCK])
        elif at == 4:
            self.restarts += 1

    def _put(self, size):
        self.ram[self.at:self.at + size], self.left, self.at = self.left[:size], self.left[size:], self.at + size

    def answer(self, seconds):
        return self.replies.pop(0) if self.replies else None

    def holds(self, step):
        return all(self.memory.get(step.first + i, b"")[:len(b)] == b for i, b in enumerate(step.blocks))


def steps():
    return Step.of("pictures", 48, bytes(i * 31 % 251 for i in range(BLOCK + 900))), Step.of("pages", 14, bytes(i * 7 % 253 for i in range(5000)))


def test_both_steps_arrive_whole_and_nowhere_else():
    link = Fake()
    writer = Writer(link, steps())
    writer.write(0)
    assert link.restarts == 1 and 14 * 8 not in link.memory          # nothing shows before the second step
    writer.write(1)
    assert all(map(link.holds, steps())) and set(link.memory) == {112, 384, 385, 386}   # 386: the spare one
    assert set(link.kept[:1]) == {386} and link.kept.count(112) == 1 and link.restarts == 2


def test_an_old_rest_in_stocks_buffer_does_no_harm():
    link = Fake()
    link.send(pieces(b"old rest")[0].ljust(LENGTH, b"\0"))
    Writer(link, steps()).write(0)
    assert link.holds(steps()[0])


def test_a_lost_answer_only_means_asking_again():
    link = Fake()
    link.faults = {1: "answer lost", 591: "answer lost", 593: "busy", 595: "busy"}
    Writer(link, steps()).write(0)
    assert link.holds(steps()[0])
    # first the message that empties the buffer, then each block's; each goes again when the answer is lost or says busy (EV-396)
    assert link.kept == [386] * 2 + [384] * 4 + [385]


def test_an_answer_to_an_earlier_question_does_not_count():
    link = Fake()
    link.replies.append(b"\x24\x09" + bytes.fromhex("5aa5068300aa010002"))
    link.faults = {1: "answer lost"}
    Writer(link, steps()).write(0)
    assert link.kept[:3] == [386, 386, 384]


def test_a_power_cut_is_told_and_can_be_done_again():
    for at in (0, 300, 589, 600):
        link = Fake()
        link.faults = {at: "power cut"}
        writer = Writer(link, steps())
        with pytest.raises(ScreenError, match="run this step again"):
            writer.write(0)
        link.gone, link.left, link.at = False, b"", 0
        writer.write(0)
        assert link.holds(steps()[0])


def test_it_stops_without_an_answer_without_stock_and_for_a_real_wheel():
    silent = Fake()
    silent.answer = lambda seconds: None
    with pytest.raises(ScreenError, match="Nothing of ours"):
        Writer(silent, steps()).write(0)
    assert not any(silent.holds(s) for s in steps())
    ours = Fake(stock=False)
    with pytest.raises(ScreenError, match="has to run stock"):
        Writer(ours, steps()).write(0)
    assert ours.n == 0
    real = Fake()
    real.simulated = False
    with pytest.raises(ScreenError, match="made for"):
        Writer(real, steps())


def test_a_smaller_memory_only_hits_what_part_two_puts_back():
    """With 8 MB, our slots would be 16 to 27. The Tuner writes 14, 16 to 21, 22 and 23 to 31 (EV-356)."""
    link = Fake(blocks=0x100)
    whole = Step.of("pictures", 48, bytes(screen_update.SLOT * 12 - BLOCK)), steps()[1]
    Writer(link, whole).write(0)
    assert {n // 8 for n in link.memory} == set(range(16, 28))


def test_answers():
    assert done(b"\x24\x09" + bytes.fromhex("5aa5068300aa010002") + bytes(8)) is True
    assert done(b"\x24\x09" + bytes.fromhex("5aa5068300aa015a02")) is False
    assert done(None) is None and done(b"\x24\x09" + bytes.fromhex("5aa5068300ab010002")) is None
