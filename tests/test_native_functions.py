"""The function matcher, on made-up exports. No vendor code."""

import importlib.util
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("native_functions", ROOT / "tools" / "native-analysis" / "functions.py")
tool = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tool
spec.loader.exec_module(tool)

BASE = 0x08010000


def export(folder, functions, words=()):
    """functions: {address: (instructions, callees)}. words: constants stored at BASE + 0x800."""
    folder.mkdir()
    callers = {a: [c for c, (_, callees) in functions.items() if a in callees] for a in functions}
    table, listing, source = ["addr\tsize\tstatus\tcallers\tcallees"], [], []
    for address, (instructions, callees) in functions.items():
        joined = [",".join(f"{x:08x}" for x in group) for group in (callers[address], callees)]
        table.append(f"{address:08x}\t{2 * len(instructions)}\tok\t" + "\t".join(joined))
        listing.append(f"\n; @{address:08x}")
        listing += [f"{address + 2 * i:08x}  {text}" for i, text in enumerate(instructions)]
        source.append(f"\n/* @{address:08x} */\nvoid FUN_{address:08x}(int a,int b)\n{{ }}\n")
    (folder / "functions.tsv").write_text("\n".join(table) + "\n")
    (folder / "listing.txt").write_text("\n".join(listing) + "\n")
    (folder / "pseudocode.c").write_text("".join(source))
    image = folder / "image.bin"
    image.write_bytes(bytes(0x800) + b"".join(struct.pack("<I", w) for w in words))
    return tool.load(folder, image, BASE, "arm")


LEAF = ["ldr r0,[0x08010800]", "ldr r1,[r0,#0x4]", "adds r1,#0x1", "str r1,[r0,#0x4]", "bx lr"]
LOOP = ["movs r2,#0x0", "adds r2,#0x1", "cmp r2,#0x10", "bne 0x08010102", "muls r0,r2", "eors r0,r1", "bx lr"]


def caller(*targets):
    return ["push {r4,lr}", *(f"bl 0x{t:08x}" for t in targets), "movs r0,#0x7", "pop {r4,pc}"]


def build(tmp_path, name, shift=0, leaf=LEAF, loop=LOOP, word=0x20000100):
    a, b, c = (BASE + x + shift for x in (0x100, 0x200, 0x300))
    return export(tmp_path / name, {a: (loop, []), b: (leaf, []), c: (caller(a, b), [a, b])}, [word]), (a, b, c)


def test_moved_code_with_moved_variables_is_the_same(tmp_path):
    one, left = build(tmp_path, "one")
    two, right = build(tmp_path, "two", shift=0x40, word=0x20000180)
    assert tool.match(one, two) == {x: (y, "same") for x, y in zip(left, right)}


def test_another_constant_is_reported_as_numbers(tmp_path):
    one, left = build(tmp_path, "one")
    faster = [t.replace("#0x10", "#0x20") for t in LOOP]
    two, right = build(tmp_path, "two", loop=faster)
    assert tool.match(one, two)[left[0]] == (right[0], "numbers")
    assert tool.match(one, two)[left[1]] == (right[1], "same")


def test_a_register_block_change_is_not_called_the_same(tmp_path):
    one, left = build(tmp_path, "one", word=0x40004400)
    two, _ = build(tmp_path, "two", word=0x40004C00)
    assert tool.match(one, two)[left[1]][1] == "numbers"
    assert tool.registers(one[left[1]]) == [0x40004400]


def test_changed_code_is_paired_through_its_caller(tmp_path):
    one, left = build(tmp_path, "one")
    longer = LOOP[:4] + ["lsls r0,r0,#0x2"] + LOOP[4:]
    two, right = build(tmp_path, "two", loop=longer)
    address, how = tool.match(one, two)[left[0]]
    assert address == right[0] and how.startswith("changed")


def test_a_changed_caller_is_paired_through_what_it_calls(tmp_path):
    one, left = build(tmp_path, "one")
    two, right = build(tmp_path, "two", shift=0x40)
    two[right[2]].lines.insert(1, "nop")
    two[right[2]].shape.insert(1, "nop")
    address, how = tool.match(one, two)[left[2]]
    assert address == right[2] and how.startswith("changed")


def test_short_functions_are_told_apart_by_their_callers(tmp_path):
    def program(name, first, second):
        a, b, c, d = (BASE + x for x in (0x100, 0x110, 0x200, 0x300))
        return export(tmp_path / name, {a: ([f"movs r0,#0x{first:x}", "bx lr"], []), b: ([f"movs r0,#0x{second:x}", "bx lr"], []),
                                        c: (LEAF + [f"b 0x{a:08x}"], [a]), d: (LOOP + [f"b 0x{b:08x}"], [b])}, [0x20000100])

    pairs = tool.match(program("one", 1, 2), program("two", 3, 4))
    assert pairs[BASE + 0x100] == (BASE + 0x100, "numbers")
    assert pairs[BASE + 0x110] == (BASE + 0x110, "numbers")


def test_unrelated_code_is_left_unpaired(tmp_path):
    one, left = build(tmp_path, "one")
    other = ["cpsid i", "dsb #0xf", "wfi", "isb #0xf", "nop", "movs r2,#0x0", "bx lr"]
    two, _ = build(tmp_path, "two", loop=other)
    assert left[0] not in tool.match(one, two)


def test_a_new_list_keeps_our_words(tmp_path):
    functions, (a, b, _) = build(tmp_path, "one")
    old = tmp_path / "old.tsv"
    old.write_text("\t".join(tool.COLUMNS) + f"\n{a:08x}\t0\tspin\tcounts to 16\tread\n")
    rows = {row[0]: row for row in tool.rows(functions, tool.read_names(old))}
    assert rows[f"{a:08x}"][1:7] == (str(2 * len(LOOP)), "spin", "counts to 16", "read", "2", "no")
    assert rows[f"{b:08x}"][2:5] == ("", "", "not read")


LISTS = sorted(p for p in (ROOT / "docs/firmware/functions").glob("*.tsv") if "-vs-" not in p.name)


@pytest.mark.parametrize("path", LISTS, ids=lambda p: p.stem)
def test_published_lists_are_well_formed(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    assert tuple(lines[0].split("\t")) == tool.COLUMNS
    rows = [line.split("\t") for line in lines[1:]]
    assert all(len(row) == len(tool.COLUMNS) for row in rows)
    addresses = [int(row[0], 16) for row in rows]
    assert addresses == sorted(set(addresses))
    known = {"read", "library", "guess", "not read", "leftover", "copy"}
    assert {row[4] for row in rows} <= known
    assert not [row[0] for row in rows if row[4] in ("read", "library", "guess") and not row[2]]


@pytest.mark.parametrize("path", LISTS, ids=lambda p: p.stem)
def test_an_endless_loop_is_only_a_jump(path):
    """Longer code that looks like one hides something, such as a restart the decompiler left out."""
    rows = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()[1:]]
    assert not [row[0] for row in rows if row[2] in ("endless_loop", "empty") and int(row[1]) > 4]


def test_the_overview_counts_what_the_lists_hold():
    text = (ROOT / "docs/firmware/functions/README.md").read_text(encoding="utf-8")
    assert LISTS
    for path in LISTS:
        words = [line.split("\t")[4] for line in path.read_text(encoding="utf-8").splitlines()[1:]]
        numbers = [len(words), *(words.count(w) for w in ("read", "library", "guess", "not read"))]
        assert f"]({path.name}) | " + " | ".join(map(str, numbers)) + " |" in text, path.name
