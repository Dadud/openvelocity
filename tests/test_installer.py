"""The install and return tool on the simulated wheel, with a fault at every step."""
import hashlib
import json
import re
from pathlib import Path

import pytest

from openvelocity import identity, installer, settings
from openvelocity.installer import OURS, STOCK, Installer, InstallError, SimulatedLink
from openvelocity.updater_sim import (ENTER_BOOT_PACKET, FINISH_PACKET, MAIN, MOTOR, PANEL, RADIO, BootDevice, Loader,
                                      StockPackage)


def made_up(seed: int, size: int) -> bytes:
    """A program with a valid start and check sum, and nothing real in it."""
    words = [0x20010000, 0x08010101] + [(seed * 7919 + i * 104729) & 0xFFFFFFFF for i in range(size // 4 - 3)]
    total = 0x811C9DC5
    for word in words:
        total = (total ^ word) * 0x01000193 & 0xFFFFFFFF
    return b"".join(w.to_bytes(4, "little") for w in (*words, total))


PROGRAM = made_up(1, 1200)
PACKAGE = StockPackage(bytes(i * 31 % 251 for i in range(0x48000)) + made_up(2, 1500))


class Setup:
    def __init__(self, tmp_path, loader=Loader(), program=PROGRAM):
        self.note = tmp_path / "update.json"
        self.note.unlink(missing_ok=True)
        self.device = BootDevice(PACKAGE, loader, (program,))
        self.link = SimulatedLink(self.device, {STOCK: PACKAGE.part(MAIN), OURS: program})
        self.said = []
        self.program = program

    def tool(self, stock=PACKAGE):
        """A new run of the program: it remembers nothing but the note."""
        return Installer(self.link, stock, self.program, self.note, self.said.append)

    def others_untouched(self):
        return self.device.touched <= {MAIN} and all(
            self.device.flash[tag].startswith(PACKAGE.part(tag)) for tag in (RADIO, MOTOR, PANEL))


@pytest.fixture
def wheel(tmp_path):
    return Setup(tmp_path)


def test_install_and_return(wheel):
    wheel.tool().install()
    assert wheel.link.look().program == OURS and not wheel.note.exists()
    wheel.tool().install()  # a newer build over an older one goes the same way
    wheel.tool().restore()
    assert wheel.device.runs(PACKAGE) and wheel.others_untouched() and not wheel.note.exists()


def test_nothing_is_sent_to_a_wheel_that_already_runs_stock(wheel):
    wheel.tool().restore()
    assert wheel.link.sent == [] and wheel.device.state == "normal"


LOADERS = [Loader(keeps_note=note, by_number=number) for note in (True, False) for number in (True, False)]


@pytest.mark.parametrize("loader", LOADERS, ids=lambda x: f"note={x.keeps_note} numbers={x.by_number}")
@pytest.mark.parametrize("goal", [OURS, STOCK])
def test_a_power_cut_at_any_step_can_be_picked_up(tmp_path, goal, loader):
    steps = len(Setup(tmp_path).tool().plans[goal])
    assert steps > 15
    for cut in range(steps):
        wheel = Setup(tmp_path, loader)
        if goal == STOCK:
            wheel.tool().install()
        wheel.link.cut_at = len(wheel.link.sent) + cut
        try:
            wheel.tool()._change(goal)
        except InstallError as exc:
            assert "run this again" in str(exc)
        wheel.link.power_on()
        if wheel.link.look().state == installer.SILENT:
            with pytest.raises(InstallError, match="Hold only View"):
                wheel.tool()._change(goal)
            wheel.link.power_on(buttons=True)
        wheel.tool()._change(goal)
        assert wheel.link.look().program == goal and wheel.others_untouched() and not wheel.note.exists(), cut


@pytest.mark.parametrize("kind", ["lose", "lose_reply"])
def test_a_lost_message_at_any_step_starts_the_write_over(tmp_path, kind):
    plan = Setup(tmp_path).tool().plans[OURS]
    for lost in range(len(plan) - 1):
        wheel = Setup(tmp_path)
        setattr(wheel.link, kind, {lost})
        wheel.tool().install()
        assert wheel.link.look().program == OURS and wheel.others_untouched()
        assert wheel.link.sent.count(FINISH_PACKET) == 1 and wheel.link.sent[lost + 1] == plan[0]


def test_a_lost_finish_can_be_picked_up(wheel):
    wheel.link.lose = {len(wheel.tool().plans[OURS]) - 1}
    with pytest.raises(InstallError, match="run this again"):
        wheel.tool().install()
    wheel.tool().install()
    assert wheel.link.look().program == OURS


def test_a_silent_wheel_is_never_told_to_finish(wheel):
    wheel.link.lose = set(range(1000))
    with pytest.raises(InstallError, match="never answered.*stock Tuner"):
        wheel.tool().install()
    assert FINISH_PACKET not in wheel.link.sent and len(wheel.link.sent) == installer.TRIES
    assert wheel.tool().unfinished() == OURS
    wheel.link.lose = set()
    wheel.tool().restore()  # changing your mind halfway is fine
    assert wheel.device.runs(PACKAGE)


def test_wheels_it_does_not_know_are_left_alone(wheel):
    wheel.link.version = "1.78"
    with pytest.raises(InstallError, match="1.78"):
        wheel.tool().install()
    wheel.link.version = installer.STOCK_VERSION
    wheel.link.programs.pop(STOCK)
    with pytest.raises(InstallError, match="something unknown"):
        wheel.tool().install()
    wheel.device.connected = False
    with pytest.raises(InstallError, match="No wheel found"):
        wheel.tool().install()
    assert wheel.link.sent == [] and wheel.device.state == "normal" and not wheel.note.exists()


def test_update_mode_without_a_matching_note_is_left_alone(wheel):
    wheel.link.enter()
    with pytest.raises(InstallError, match="stock Tuner"):
        wheel.tool().install()
    wheel.tool()._note(OURS).write(wheel.note)
    other = StockPackage(PACKAGE.data[:-4] + b"abcd")
    with pytest.raises(InstallError, match="another stock version"):
        wheel.tool(other).restore()
    wheel.note.write_text("{", encoding="utf-8")
    with pytest.raises(InstallError, match="can't be read"):
        wheel.tool().restore()
    assert wheel.link.sent == []


def test_no_note_no_update(tmp_path):
    wheel = Setup(tmp_path)
    wheel.note = tmp_path / "missing" / "update.json"
    with pytest.raises(InstallError, match="nothing was started"):
        wheel.tool().install()
    assert wheel.device.state == "normal" and wheel.link.sent == []


def test_damaged_programs_are_refused(wheel):
    for bad in (PROGRAM[:-4], PROGRAM[:600] + b"\0" + PROGRAM[601:], b"", PROGRAM + b"\0", PACKAGE.data):
        with pytest.raises(InstallError):
            Installer(wheel.link, PACKAGE, bad, wheel.note)


def test_this_file_reaches_no_device_and_a_real_wheel_gets_approved_files_only(wheel):
    wheel.link.simulated = False
    with pytest.raises(InstallError, match="approved for a real wheel"):
        wheel.tool()
    source = Path(installer.__file__).read_text(encoding="utf-8")
    assert set(re.findall(r"^\s*(?:from|import) (\S+)", source, re.M)) == {
        "__future__", "argparse", "dataclasses", "hashlib", "json", "os", "pathlib", "sys", "tempfile", "typing",
        ".", ".updater_sim"}  # nothing that can reach a device


def archive(tmp_path, data=PACKAGE.data, version="192", listed=None):
    folder = tmp_path / "archive"
    (folder / "firmware").mkdir(parents=True, exist_ok=True)
    (folder / "firmware" / installer.STOCK_FILE).write_bytes(data)
    (folder / "firmware" / "VelocityOneTuner_Firmware_Version.bin").write_text(version, encoding="ascii")
    listed = data if listed is None else listed
    (folder / "MANIFEST.txt").write_text(f"{hashlib.md5(listed).hexdigest()}  {hashlib.sha256(listed).hexdigest()}  "
                                         f"{len(listed)}  {installer.STOCK_FILE}\n", encoding="utf-8")
    return folder


def test_the_way_back_is_checked_first(tmp_path):
    assert installer.load_stock(archive(tmp_path)).data == PACKAGE.data
    with pytest.raises(InstallError, match="damaged"):
        installer.load_stock(archive(tmp_path, listed=b"another file"))
    with pytest.raises(InstallError, match="version 178"):
        installer.load_stock(archive(tmp_path, version="178"))
    with pytest.raises(InstallError, match="no way back"):
        installer.load_stock(tmp_path / "nothing here")


@pytest.mark.parametrize("extra", [[], ["--fault", "cut"], ["--fault", "lost"], ["--fault", "cut", "--forgets"]],
                         ids=lambda x: " ".join(x) or "no fault")
def test_the_rehearsal(tmp_path, capsys, extra):
    program = tmp_path / "ours.bin"
    program.write_bytes(PROGRAM)
    assert installer.main([str(program), "--archive", str(archive(tmp_path)), *extra]) == 0
    out = capsys.readouterr().out
    assert out.startswith("SIMULATION") and "Stock is back, byte for byte" in out
    assert ("went away" in out) == ("cut" in extra) and ("Starting the write over" in out) == ("lost" in extra)
    assert ("with View held" in out) == ("--forgets" in extra)


def test_our_real_build_is_accepted(tmp_path):
    from test_firmware_checks import build
    if not build.find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    program = build.build("main", tmp_path).read_bytes()
    wheel = Setup(tmp_path, program=program)
    wheel.tool().install()
    assert wheel.link.look().program == OURS and ENTER_BOOT_PACKET not in wheel.link.sent


MINE = settings.Settings().with_profile(0, force=35).encode()


def test_settings_survive_a_trip_to_stock_and_back(wheel):
    wheel.tool().install()
    wheel.link.kept = MINE
    wheel.tool().restore()
    wheel.link.kept = settings.Settings().encode()  # suppose the wheel lost them on the way
    wheel.tool().install()
    assert wheel.link.kept == MINE and "Put the saved settings back." in wheel.said


def test_unreadable_settings_never_block_the_way_back(wheel):
    wheel.tool().install()
    wheel.link.kept = b"\0" * settings.SIZE
    wheel.tool().restore()
    assert wheel.device.runs(PACKAGE) and any("could not be saved" in text for text in wheel.said)
    wheel.note.with_name("settings.json").write_text("{", encoding="utf-8")
    wheel.tool().install()
    assert any("can't be used" in text for text in wheel.said) and wheel.link.look().program == OURS


def test_a_wheel_that_only_had_to_restart_is_not_written_again(wheel):
    wheel.tool().install()
    wheel.tool()._note(OURS, complete=True).write(wheel.note)
    sent = len(wheel.link.sent)
    wheel.tool().install()
    assert len(wheel.link.sent) == sent and not wheel.note.exists()
    wheel.tool()._note(OURS).write(wheel.note)  # not everything had arrived
    wheel.tool().install()
    assert len(wheel.link.sent) > sent


def test_another_build_than_the_one_sent_is_noticed(tmp_path):
    def named(version):
        words = made_up(1, 1200)[:-4]
        body = words[:400] + identity.Firmware(version, True).encode() + words[400 + identity.SIZE:]
        total = 0x811C9DC5
        for i in range(0, len(body), 4):
            total = (total ^ int.from_bytes(body[i:i + 4], "little")) * 0x01000193 & 0xFFFFFFFF
        return body + total.to_bytes(4, "little")
    wheel = Setup(tmp_path, program=named((0, 1, 0)))
    wheel.tool().install()
    assert "Done. The wheel runs OpenVelocity 0.1.0 (test build)." in wheel.said
    wheel.program = named((0, 2, 0))
    wheel.tool()._note(OURS, complete=True).write(wheel.note)
    with pytest.raises(InstallError, match="0.1.0 .test build. instead of OpenVelocity 0.2.0"):
        wheel.tool().install()
    assert not wheel.note.exists()


def test_inspect_and_report_change_nothing_and_name_no_folder(wheel, tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path.parent)  # as on Windows, where both are the user's
    tool = wheel.tool()
    assert tool.inspect()["wheel"]["program"] == STOCK and not list(tmp_path.iterdir())
    tool.say(f"problem with {tmp_path / 'x'!s} and {str(tmp_path / 'y')!r}")
    out = tmp_path / "report.json"
    tool.report(out)
    text = out.read_text(encoding="utf-8")
    assert wheel.link.sent == [] and tmp_path.name not in text
    assert json.loads(text)["would send"][OURS]["chips"] == ["main"] and "(folder)" in text


@pytest.mark.parametrize("at, word", [(0, 0x20000000), (0, 0x20010004), (4, 0x08010100), (4, 0x0800FFFF), (4, 0x08030001)])
def test_a_whole_program_for_another_place_is_refused(wheel, at, word):
    body = bytearray(PROGRAM[:-4])
    body[at:at + 4] = word.to_bytes(4, "little")
    total = 0x811C9DC5
    for i in range(0, len(body), 4):
        total = (total ^ int.from_bytes(body[i:i + 4], "little")) * 0x01000193 & 0xFFFFFFFF
    with pytest.raises(InstallError, match="main chip"):
        installer.check_program(bytes(body) + total.to_bytes(4, "little"))


@pytest.mark.parametrize("change", [{"goal": "other"}, {"stock": 1}, {"program": None}, {"complete": "yes"}])
def test_a_note_that_makes_no_sense_stops_everything(wheel, change):
    good = {"goal": OURS, "stock": "a", "program": "b", "complete": False}
    wheel.note.write_text(json.dumps(good | change), encoding="utf-8")
    with pytest.raises(InstallError, match="makes no sense"):
        installer.Note.read(wheel.note)
