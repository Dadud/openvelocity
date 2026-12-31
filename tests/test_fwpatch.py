"""The firmware patch tool and the SELECT latch patch. Never contacts a wheel."""
from dataclasses import replace
from pathlib import Path
import random
import re

import pytest

from openvelocity import fwpatch
from openvelocity.config import resolve_archive
from openvelocity.fwpatch import (
    PROTECTED, Edit, Patch, PatchError, apply_patch, load_patch, main, part_bytes, sha256, verify)
from openvelocity.thumb_sim import ThumbSim, load_words

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "tools" / "firmware-patch" / "select-latch.json"
STOCK_NAME = "VelocityOneTuner_Firmware.bin"

MAIN, SIZE = 0x48000, 0x6E218
FAKE = bytes(random.Random(1).randrange(255) for _ in range(SIZE - 256)) + b"\xff" * 256
SPACE = 0x08010000 + SIZE - 256 - MAIN


def fake_patch(*edits: Edit, part: int = 4) -> Patch:
    return Patch("t", "test", sha256(FAKE), part, edits)


def code_edit(address: int = 0x08011000, new: bytes = b"\x00\xbf") -> Edit:
    at = MAIN + address - 0x08010000
    return Edit(address, new, sha256(FAKE[at:at + len(new)]), "code")


def test_only_the_declared_bytes_change():
    out, changes = apply_patch(FAKE, fake_patch(code_edit(), Edit(SPACE, b"\x01\x02", "blank", "new")))
    assert {i for i, (a, b) in enumerate(zip(FAKE, out)) if a != b} <= {
        MAIN + 0x1000, MAIN + 0x1001, SIZE - 256, SIZE - 255}
    assert [c.length for c in changes] == [2, 2]


@pytest.mark.parametrize("part", [1, 2, 5])
def test_motor_radio_and_unknown_parts_are_refused(part):
    with pytest.raises(PatchError, match="must not be patched"):
        apply_patch(FAKE, fake_patch(code_edit(), part=part))


@pytest.mark.parametrize("edit,message", [
    (Edit(0x08010004, b"\x00", "blank", "reset vector"), "outside"),
    (Edit(0x08000000, b"\x00", "blank", "below the part"), "outside"),
    (Edit(0x08010000 + SIZE - MAIN - 1, b"\x00\x00", "blank", "past the end"), "outside"),
    (Edit(0x08011000, b"\x00\xbf", "blank", "not blank"), "not blank"),
    (Edit(0x08011000, b"\x00\xbf", "0" * 64, "wrong hash"), "not what the patch expects"),
    (Edit(0x08011000, b"", "blank", "empty"), "empty"),
])
def test_bad_edits_are_refused(edit, message):
    with pytest.raises(PatchError, match=message):
        apply_patch(FAKE, fake_patch(edit))


def test_overlap_wrong_input_and_stray_changes_are_refused():
    with pytest.raises(PatchError, match="overlaps"):
        apply_patch(FAKE, fake_patch(code_edit(), code_edit(0x08011001, b"\x00")))
    with pytest.raises(PatchError, match="not the stock file"):
        apply_patch(FAKE + b"\x00", fake_patch(code_edit()))
    stray = bytearray(FAKE)
    stray[MAIN + 0x2000] ^= 1
    with pytest.raises(PatchError, match="outside the declared"):
        verify(FAKE, bytes(stray), [(MAIN + 0x1000, MAIN + 0x1002, "code")])
    motor = bytearray(FAKE)
    motor[0x30000] ^= 1
    with pytest.raises(PatchError, match="motor controller"):
        verify(FAKE, bytes(motor), [(0x30000, 0x30001, "motor")])


def test_command_line_never_overwrites(tmp_path, capsys):
    stock = tmp_path / "stock.bin"
    stock.write_bytes(FAKE)
    assert main([str(PATCH), str(stock), "-o", str(stock)]) == 1
    assert "refused" in capsys.readouterr().err
    assert stock.read_bytes() == FAKE


# -- the SELECT latch payload, on its own ---------------------------------------------

BUTTONS, DPAD, HELD, LOCK, PAGE = 0x2000A2B0, 0x2000A2B2, 0x20000773, 0x200001E8, 0x20002C17
STATE = 0x2000FFF0
STOCK_CALLS = {0x080260FE: "select", 0x08026326: "back", 0x08025C18: "previous", 0x08025E66: "next"}
SELECT, UP, RIGHT, DOWN, LEFT = 0x80, 0x10, 0x20, 0x40, 0x80
DASH, MENU = 7, 8


class Latch:
    """Our handler alone: blank flash plus our own bytes, with the stock calls recorded."""

    def __init__(self, page: int = DASH, ram: int = 0):
        payload = load_patch(PATCH).edits[1]
        self.entry = payload.address
        self.sim = ThumbSim(payload.new, payload.address)
        self.calls: list[str] = []
        for address, name in STOCK_CALLS.items():
            self.sim.stubs[address] = lambda sim, name=name: self.calls.append(name)
        load_words(self.sim, STATE, ram.to_bytes(4, "little"))
        self.sim.ram[PAGE] = page

    def frame(self, buttons: int = 0, dpad: int = 0) -> tuple[list[str], int]:
        """One rim frame. Returns the stock calls made and the D-pad byte left for the game."""
        self.calls.clear()
        self.sim.writes.clear()
        self.sim.ram[BUTTONS], self.sim.ram[DPAD] = buttons, dpad
        sp = self.sim.r[13]
        self.sim.call(self.entry)
        assert self.sim.r[13] == sp
        outside = {a for a, _, _ in self.sim.writes if not sp - 64 <= a < sp}
        assert outside <= {HELD, DPAD, STATE}
        return list(self.calls), self.sim.ram[DPAD]


def test_latch_off_leaves_the_game_alone():
    latch = Latch()
    for dpad in range(256):
        assert latch.frame(dpad=dpad) == ([], dpad)


@pytest.mark.parametrize("ram", [0, 0xFFFFFFFF, 0x4F550100, 0x12345678])
def test_random_memory_at_power_on_starts_unlatched(ram):
    assert Latch(ram=ram).frame(dpad=UP) == ([], UP)


def test_select_on_the_dash_toggles_the_latch_once_per_press():
    latch = Latch()
    for _ in range(5):
        assert latch.frame(SELECT)[0] == []  # held: one toggle only
    latch.frame()
    assert latch.frame(dpad=UP | 0x05) == (["previous"], 0x05)  # other bits of the byte survive
    assert latch.frame(dpad=UP) == ([], 0)  # holding does not repeat
    latch.frame()
    latch.frame(SELECT)
    latch.frame()
    assert latch.frame(dpad=UP) == ([], UP)


def test_latched_dpad_drives_the_menu():
    latch = Latch()
    latch.frame(SELECT)
    latch.frame()
    for dpad, call in ((UP, "previous"), (DOWN, "next"), (RIGHT, "select"), (LEFT, "back")):
        assert latch.frame(dpad=dpad) == ([call], 0)
        latch.frame()


def test_select_still_confirms_on_other_pages():
    latch = Latch(page=MENU)
    assert latch.frame(SELECT)[0] == ["select"]
    assert latch.frame(SELECT)[0] == []
    latch.frame()
    assert latch.frame(dpad=UP) == ([], UP)  # and never latched


def test_a_dpad_direction_held_while_latching_does_not_act():
    latch = Latch()
    latch.frame(dpad=UP)
    assert latch.frame(SELECT, UP) == ([], 0)


def test_menu_lock_blocks_everything():
    latch = Latch()
    latch.sim.ram[LOCK] = 1
    latch.frame(SELECT)
    latch.frame()
    assert latch.frame(dpad=UP) == ([], UP)


# -- the real stock code, before and after (needs a private copy of the firmware) --------

HOOK, HOOK_END = 0x0801A17E, 0x0801A1A4
HAT, HAT_END, HAT_VALUE = 0x080172EE, 0x080173A6, 0x20009C58 + 0xF


@pytest.fixture(scope="module")
def images():
    path = Path(resolve_archive()) / "firmware" / STOCK_NAME
    if not path.exists():
        pytest.skip("no private stock firmware configured")
    stock = path.read_bytes()
    return stock, apply_patch(stock, load_patch(PATCH))[0]


def run_frame(image: bytes, ram: dict[int, int]) -> tuple[list[str], dict[int, int]]:
    """Run the SELECT block, then the stock code that turns the D-pad into the game's hat."""
    sim = ThumbSim(image[MAIN:], 0x08010000)
    sim.ram = dict(ram)
    calls: list[str] = []
    for address, name in STOCK_CALLS.items():
        sim.stubs[address] = lambda s, name=name: calls.append(name)
    sim.run(HOOK, HOOK_END)
    sp = sim.r[13]
    sim.r[4], sim.r[6], sim.r[9] = 0x20009C58, 0x2000A2AC, 0
    sim.ram[sp + 8] = 0
    sim.run(HAT, HAT_END)
    return calls, sim.ram


def test_patch_leaves_motor_and_radio_identical(images):
    stock, patched = images
    assert all(part_bytes(stock, p) == part_bytes(patched, p) for p in PROTECTED)
    assert part_bytes(stock, 3) == part_bytes(patched, 3)
    assert sum(a != b for a, b in zip(stock, patched)) == 218


def test_unlatched_behavior_matches_stock(images):
    stock, patched = images
    rng = random.Random(2)
    for _ in range(300):
        page = rng.choice([p for p in range(2, 0x3B) if p != DASH])
        ram = {BUTTONS: rng.randrange(256), DPAD: rng.randrange(256), PAGE: page,
               HELD: rng.randrange(2), LOCK: rng.choice([0, 0, 1])}
        want, before = run_frame(stock, ram)
        got, after = run_frame(patched, ram)
        assert got == want
        assert all(after.get(a, 0) == before.get(a, 0) for a in (HELD, DPAD, BUTTONS, PAGE, HAT_VALUE))


def test_latched_dpad_is_hidden_from_the_game(images):
    stock, patched = images
    held = {BUTTONS: 0, DPAD: UP, PAGE: DASH}
    assert run_frame(stock, held)[1][HAT_VALUE] == 1  # hat up
    _, ram = run_frame(patched, {BUTTONS: SELECT, DPAD: 0, PAGE: DASH})
    _, ram = run_frame(patched, {**ram, BUTTONS: 0})
    calls, ram = run_frame(patched, {**ram, **held})
    assert calls == ["previous"] and ram[HAT_VALUE] == 0


def test_wrong_file_is_refused(images):
    stock, patched = images
    with pytest.raises(PatchError, match="not the stock file"):
        apply_patch(patched, load_patch(PATCH))
    with pytest.raises(PatchError, match="must not be patched"):
        apply_patch(stock, replace(load_patch(PATCH), part=2))


def menu_step(image: bytes, function: int, page: int) -> tuple[list[int], int]:
    """Run a real stock menu function. Returns the pages it opens and the selected item."""
    sim = ThumbSim(image[MAIN:], 0x08010000)
    sim.ram[PAGE] = page
    pages: list[int] = []
    sim.stubs[0x08025614] = lambda s: pages.append(s.r[0])  # switch page
    for quiet in (0x08014E08, 0x08026566, 0x0801E51C):  # wake timer, redraw, display send
        sim.stubs[quiet] = lambda s: 0
    sim.call(function, 1)
    return pages, sim.ram.get(0x20002C76, 0)


def test_stock_menu_functions_do_what_the_patch_assumes(images):
    stock, _ = images
    select, back, previous, next_item = STOCK_CALLS
    assert menu_step(stock, select, DASH) == ([], 0)  # so the dash is free for the latch
    assert menu_step(stock, next_item, DASH)[0] == [MENU]
    assert menu_step(stock, back, MENU)[0] == [DASH]
    assert menu_step(stock, next_item, MENU) == ([], 1)
    assert menu_step(stock, previous, MENU)[1] != 1


def test_every_tool_and_the_docs_agree_where_each_program_is():
    """A wrong border would let a patch reach the radio or motor program."""
    from openvelocity import updater_sim

    text = (Path(__file__).parents[1] / "docs/protocol/firmware-update.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d) \| `(0x\w+)`–(?:`(0x\w+)`|end) \| `(0x\w+)`", text, re.M)
    documented = {int(n): (int(a, 16), int(b, 16) if b else None, int(tag, 16)) for n, a, b, tag in rows}
    ours = {**fwpatch.PATCHABLE, **fwpatch.PROTECTED}
    assert {n: (r.start, r.end) for n, r in ours.items()} == {n: d[:2] for n, d in documented.items()}
    assert [(p.start, p.end, p.tag) for p in updater_sim.PARTS] == [documented[n] for n in (1, 2, 3, 4)]
    assert set(fwpatch.PATCHABLE) == {3, 4}
