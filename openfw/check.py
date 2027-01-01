"""Check a built program for things it must never do, by reading its machine code.

    python openfw/check.py OUTPUT_DIR        (after build.py)

The source can promise that; this looks at what the compiler made. Constants are followed along every
path through a function, and forgotten when a called function overwrites them, so the address of most stores is known.
A program fails when:
- a store goes to a register that isn't on the list below, or into the loader's flash;
- anything holds the address of the option bytes or of the register that unlocks them: a wrong
  value there can lock a chip for good;
- a function that isn't on the short list touches the flash controller, or erases another page;
- a call goes through a pointer, functions call each other in a circle, or the deepest chain of
  calls needs more stack than there is;
- too little was seen for any of this to mean something.
A store whose address isn't known is only counted. The simulated board catches those when they run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import subprocess
import sys

from build import find_tool

M32 = 0xFFFFFFFF
FLASH_CONTROL = range(0x40022000, 0x40022400)
FLASH_SPEED = 0x40022000  # wait states only
OPTIONS = (*range(0x1FFFF800, 0x1FFFF810), 0x40022008)
LOADER = range(0x08000000, 0x08010000)
CENTER_PAGE, START_PAGE = 0x0804E000, 0x0804F000  # the motor chip's two saved angles
SAVED, LOG = 0x08039000, (0x0803E000, 0x0803E800)


def _block(start: int, *offsets: int) -> set[int]:
    return {start + offset for offset in offsets}


GPIO = (0, 4, 12, 16, 20)
TIMER = (0, 8, 12, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x34, 0x38, 0x3C, 0x40, 0x44)
UART = (0, 4, 8, 12, 16, 20)
CORE = (_block(0xE000E000, 0x10, 0x14, 0x18, 0x180, 0x184, 0x280, 0x284, 0xD08, 0xD0C)
        | _block(0x40003000, 0, 4, 8)                                        # watchdog
        | _block(0x40021000, 0, 4, 8, 12, 16, 20, 24, 28, 36) | {FLASH_SPEED}  # clocks
        | {0x40020008 + 20 * n + r for n in range(7) for r in (0, 4, 8, 12)} | {0x40020004})  # DMA
SHARED = CORE | {0x40010004} | _block(0x40010800, *GPIO) | _block(0x40010C00, *GPIO)


@dataclass(frozen=True)
class Rules:
    """What one chip's program may do."""

    registers: frozenset[int]
    ram: int
    flash_writers: frozenset[str] = frozenset()
    pages: frozenset[int] = frozenset()
    pointer_erasers: frozenset[str] = frozenset()  # erase a page they work out while running
    must_see: frozenset[int] = frozenset({0xE000ED08, 0xE000ED0C, 0x40003000})
    loader: range = LOADER                         # flash it must never write
    interrupts: tuple[str, ...] = ("fault_handler",)  # can come on top of each other, at the deepest moment
    saved_by_chip: int = 32                        # what the chip itself puts on the stack for each: 104 with its float registers


# The compiler merges these differently from version to version.
SAVING = frozenset({"flash_do", "flash_done", "make_room", "save_start", "save_step", "settings_poll", "settings_flush"})
RULES = {
    "main": Rules(
        frozenset(SHARED | _block(0x40011000, *GPIO) | _block(0x40000000, *TIMER) | _block(0x40013800, *UART)
                  | _block(0x40004400, *UART) | _block(0x40004800, *UART) | _block(0x40012400, 0, 8, 16, 0x34)
                  | {0x40007000, 0x40006C04} | _block(0x40005C00, 0, 4, 0x40, 0x44, 0x4C, 0x50, 0x54)
                  | set(range(0x40006000, 0x40006400, 2)) | _block(0x40022000, 4, 16, 20)),
        62 * 1024, frozenset({"save_loader_request", *SAVING}),
        frozenset({SAVED, *LOG}), SAVING, frozenset({0xE000ED08, 0xE000ED0C, 0x40003000, 0x40022010, 0x40022014})),
    "panel": Rules(
        frozenset(SHARED | _block(0x40012C00, *TIMER) | _block(0x40000000, *TIMER) | _block(0x40000400, *TIMER)
                  | _block(0x40004400, *UART)), 16 * 1024),
    "pedals": Rules(   # USB_BTABLE is 0 after a reset, so nothing writes it
        frozenset(CORE | _block(0x40010800, *GPIO) | _block(0x40013800, *UART) | _block(0x40012400, 4, 8, 16, 0x2C, 0x34)
                  | _block(0x40005C00, 0, 4, 0x40, 0x44, 0x4C, 0x50, 0x54) | set(range(0x40006000, 0x40006400, 2))
                  | _block(0x40022000, 4, 16, 20)),
        16 * 1024, frozenset({"flash_open", "update", "settings_save", "trial_note", "trial", "check_program", "main"}), frozenset({0x0800A000, 0x0800D000, 0x0802F800}),
        loader=range(0x08000000, 0x0800A000), must_see=frozenset({0xE000ED08, 0xE000ED0C, 0x40003000, 0x40022010, 0x40022014})),
    "motor": Rules(
        frozenset(CORE | {0xE000E100, 0xE000ED88, 0x40010004, 0x40010020, 0x40010024, 0x40007000, 0x4002102C, 0x40021030}
                  | _block(0x40010800, *GPIO) | _block(0x40010C00, *GPIO) | _block(0x40011000, *GPIO) | _block(0x40011400, *GPIO)
                  | _block(0x40011800, *GPIO) | _block(0x40012C00, *TIMER) | _block(0x40000800, *TIMER)
                  | _block(0x40001800, 0x20) | _block(0x40002000, 0, 0x10) | _block(0x40002400, 0x10, 0x14, 0x18, 0x70, 0x74, 0x78, 0x94)
                  | _block(0x40003800, 0, 4, 12, 16, 0x1C) | _block(0x40005000, *UART) | _block(0x40015000, *UART)
                  | {0x40020000 + b + 20 * n + r for b in (0, 0x400) for n in range(8) for r in (4, 8, 12, 16, 20, 24)} | {0x40020094, 0x40020098, 0x4002009C, 0x400200A0}
                  | {a + r for a in (0x40020800, 0x40020C00, 0x40021C00) for r in (0, 4, 8, 16, 0x34, 0x38)}
                  | _block(0x40022000, 4, 16, 20)),
        16 * 1024, frozenset({"flash_open", "flash_close", "erase", "put", "start_save", "center_save", "step", "main"}), frozenset({CENTER_PAGE, START_PAGE}),
        must_see=frozenset({0xE000ED08, 0xE000ED0C, 0x40003000, 0x40012C20, 0x40012C44, 0x40022010, 0x40022014}),
        loader=range(0x08000000, 0x08006000), interrupts=("current_interrupt", "fault_handler"), saved_by_chip=104),
}

# The power stage's timer may only be written by the functions named here: start-up, the fast loop, and what switches it off.
STAGE = range(0x40012C00, 0x40012C48)
STAGE_WRITERS = frozenset({"timers", "main", "reset_handler", "stage", "stage_off", "current_interrupt", "fault_handler"})


@dataclass
class Function:
    name: str
    start: int
    code: list[tuple[int, str, str]] = field(default_factory=list)  # address, instruction, operands
    words: dict[int, int] = field(default_factory=dict)             # constants kept behind the code


@dataclass
class Result:
    problems: list[str]
    known: int
    unknown: int
    stack: int
    path: list[str]
    static_ram: int


def _tool(name: str, *arguments: str) -> str:
    tool = find_tool(f"arm-none-eabi-{name}")
    if not tool:
        raise FileNotFoundError(f"arm-none-eabi-{name} not found")
    env = {**os.environ, "PATH": str(Path(tool).parent) + os.pathsep + os.environ.get("PATH", "")}
    return subprocess.run([tool, *arguments], check=True, env=env, capture_output=True, text=True).stdout


def functions(listing: str) -> list[Function]:
    found: list[Function] = []
    for line in listing.splitlines():
        if head := re.match(r"([0-9a-f]{8}) <(.+)>:$", line):
            found.append(Function(head[2], int(head[1], 16)))
        elif (part := re.match(r"\s*([0-9a-f]+):\t([0-9a-f ]+?)\s*\t(\S+)\s*(.*)$", line)) and found:
            at, what, rest = int(part[1], 16), part[3], re.sub(r"\s*[@;].*", "", part[4]).strip()
            if what.startswith("."):
                data = int(rest.split(",")[0], 16)
                for i in range({".word": 4, ".short": 2, ".byte": 1}.get(what, 0)):
                    found[-1].words[at + i] = data >> 8 * i & 0xFF
            else:
                found[-1].code.append((at, what.removesuffix(".n").removesuffix(".w"), rest))
    return found


def _number(text: str) -> int | None:
    m = re.fullmatch(r"#(-?\d+|0x[0-9a-f]+)", text.strip())
    return int(m[1], 0) if m else None


def _target(rest: str) -> int | None:
    m = re.search(r"\b([0-9a-f]{7,8}) <", rest)
    return int(m[1], 16) if m else None


CONDITION = "(?:eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)?"
JUMP = re.compile(r"b(?:eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)?$|cbn?z$")
STORE = re.compile(rf"v?str(b|h|d)?{CONDITION}$")


REGISTER = r"(?:r\d+|ip|lr|sl|fp|r9|sb)"
Known = dict[str, int]
ALL = frozenset({*(f"r{n}" for n in range(13)), "ip", "lr", "sl", "fp", "sb"})  # after a call we know nothing about


def _overwrites(code: list[Function]) -> dict[int, frozenset[str]]:
    """The registers each function may change, by its address. The compiler counts on this too:
    it keeps values in registers that a small function leaves alone. Functions always put r4 to r11 back."""
    own, calls = {}, {}
    for f in code:
        # also counts registers that are only read: too many is safe
        own[f.start] = {"lr"} | {n for _, _, rest in f.code for n in _names(rest)} & {"r0", "r1", "r2", "r3", "ip"}
        calls[f.start] = {to for _, what, rest in f.code if (what == "bl" or JUMP.match(what))
                          and (to := _target(rest)) is not None}
    grew = True
    while grew:
        grew = False
        for start, called in calls.items():
            inside = [to for to in called if to in own]
            more = own[start].union(*(own[to] for to in inside))
            grew |= more != own[start]
            own[start] = more
    return {start: frozenset(names) for start, names in own.items()}


def _returns(what: str, rest: str) -> bool:
    """Takes the program counter off the stack. GCC 13 writes `ldr pc, [sp], #4` for a lone one."""
    return what == "pop" and "pc" in rest or what == "ldr" and re.fullmatch(r"pc, \[sp\], #4", rest.strip()) is not None


def _names(text: str) -> set[str]:
    """Every register in the text, with ranges such as r4-r7 filled in."""
    found = set(re.findall(rf"\b{REGISTER}\b", text))
    for first, last in re.findall(r"\br(\d+)-r(\d+)\b", text):
        found |= {f"r{n}" for n in range(int(first), int(last) + 1)}
    return found


def _after(f: Function, at: int, what: str, rest: str, before: Known, overwrites: dict[int, frozenset[str]]) -> Known:
    """The registers whose value is known after this instruction."""
    r = dict(before)
    args = [a.strip() for a in re.split(r",\s*(?![^\[{]*[\]}])", rest)]
    if STORE.match(what) or what.startswith("stm"):
        if "!" in rest or what.startswith("str") and not args[-1].startswith("["):
            r.pop(re.search(r"\[?(\w+)", args[0] if what.startswith("stm") else args[-1 if args[-1].startswith("[") else -2])[1], None)
        return r
    if what in ("bl", "blx"):
        lost = overwrites.get(_target(rest), ALL)
        return {name: value for name, value in r.items() if name not in lost}
    if JUMP.match(what) or re.match(r"cmp|cmn|tst|teq|it|nop|push|bx|cps|dsb|isb|dmb", what):
        return r
    out, to = None, args[0]
    numbers = [_number(a) for a in args[1:]]
    if re.match(r"movs?$|movw$", what):
        out = numbers[0] if numbers[0] is not None else r.get(args[1])
    elif what == "movt" and to in r and numbers[0] is not None:
        out = r[to] & 0xFFFF | numbers[0] << 16
    elif re.match(r"(adds?|addw|subs?|subw|orrs?)$", what) and numbers and numbers[-1] is not None:
        base = r.get(args[1] if len(args) == 3 else to)
        if base is not None:
            n = numbers[-1]
            out = base + n if what.startswith("add") else base - n if what.startswith("sub") else base | n
    elif what == "ldr" and (m := re.search(r"\[pc, #(\d+)\]", rest)):
        word = (at + 4 & ~3) + int(m[1])
        if all(word + i in f.words for i in range(4)):
            out = sum(f.words[word + i] << 8 * i for i in range(4))
    for name in _names(rest if what.startswith(("ldm", "pop", "ldrd", "vmov", "umull", "smull", "umlal", "smlal")) else to):
        r.pop(name, None)
    if what.startswith("ldr") and ("!" in rest or not args[-1].startswith("[")):  # the base moves too
        r.pop(re.search(r"\[(\w+)", rest)[1], None)
    if out is not None and re.fullmatch(REGISTER, to):
        r[to] = out & M32
    return r


def _stores(f: Function, overwrites: dict[int, frozenset[str]]):
    """Yield (instruction, address written, value, operands) for every store, None where unknown."""
    if not f.code:
        return
    order = [at for at, _, _ in f.code]
    position = {at: i for i, at in enumerate(order)}
    before: list[Known | None] = [None] * len(order)
    before[0] = {}
    if any(what in ("tbb", "tbh") for _, what, _ in f.code):  # a switch can land anywhere
        before = [{} for _ in order]
    work = list(range(len(order)))[::-1] if before[-1] is not None else [0]
    conditional = 0
    skip = [False] * len(order)
    for i, (_, what, _) in enumerate(f.code):  # inside an IT block an instruction may not run
        if conditional:
            skip[i], conditional = True, conditional - 1
        if re.fullmatch(r"it[te]{0,3}", what):
            conditional = len(what) - 1
    while work:
        i = work.pop()
        at, what, rest = f.code[i]
        now = before[i]
        after = _after(f, at, re.sub(r"(?<=[a-z])(eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)$", "", what) if skip[i] else what, rest, now, overwrites)
        if skip[i]:
            after = {name: value for name, value in after.items() if now.get(name) == value}
        follow = []
        if JUMP.match(what) and (to := position.get(_target(rest))) is not None:
            follow.append(to)
        if i + 1 < len(order) and not (what in ("b", "bx") and not skip[i] or _returns(what, rest) and not skip[i]):
            follow.append(i + 1)
        for n in follow:
            old = before[n]
            new = after if old is None else {name: v for name, v in old.items() if after.get(name) == v}
            if old != new:
                before[n] = dict(new)
                work.append(n)
    for i, (at, what, rest) in enumerate(f.code):
        if not STORE.match(what) or before[i] is None:
            continue
        r = before[i]
        text = re.search(r"\[.*", rest)[0]
        memory = re.match(r"\[(\w+)(?:, (#-?\d+))?\]", text)
        base = r.get(memory[1]) if memory else None
        where = None if base is None else base + (_number(memory[2]) if memory[2] else 0) & M32
        yield at, where, r.get(rest.split(",")[0]), text
        if what.startswith("strd") and where is not None:
            yield at, where + 4, r.get(rest.split(",")[1].strip()), text


def _frame(f: Function) -> int:
    """Stack this function takes. Counts every push and every step down, so it is never too low."""
    size = 0
    for _, what, rest in f.code:
        registers = 0
        if what == "push" or what.startswith("stmdb") and rest.startswith("sp!"):
            for part in re.search(r"\{(.*)\}", rest)[1].split(","):
                ends = re.findall(r"r(\d+)", part) if "-" in part else []
                registers += int(ends[1]) - int(ends[0]) + 1 if ends else 1
        size += 4 * registers
        if what == "vpush" or what.startswith("vstmdb") and rest.startswith("sp!"):
            wide = 8 if "d" in rest.split("{")[1] else 4
            for part in re.search(r"\{(.*)\}", rest)[1].split(","):
                ends = [int(n) for n in re.findall(r"[sd](\d+)", part)]
                size += wide * (ends[-1] - ends[0] + 1)
        if what in ("sub", "subw") and rest.startswith("sp") and (n := _number(rest.split(",")[-1])):
            size += n
        if m := re.search(r"\[sp, #-(\d+)\]!", rest):
            size += int(m[1])
    return size


def check(elf: Path, target: str) -> Result:
    rules = RULES[target]
    code = functions(_tool("objdump", "-d", str(elf)))
    by_start = {f.start: f for f in code}
    overwrites = _overwrites(code)
    problems, seen, unknown = [], set(), 0

    for f in code:
        name = f.name.split(".")[0]
        words = {sum(f.words[a + i] << 8 * i for i in range(4)) for a in f.words
                 if a % 4 == 0 and all(a + i in f.words for i in range(4))}
        for bad in sorted(words & set(OPTIONS)):
            problems.append(f"{name}: holds {bad:#x}, which can lock the chip")
        for at, where, value, text in _stores(f, overwrites):
            if where is None:
                unknown += "sp" not in text
                continue
            if where >= 0x40000000:
                seen.add(where)
            if where in OPTIONS:
                problems.append(f"{name} {at:#x}: writes {where:#x}, which can lock the chip")
            elif where in rules.loader:
                problems.append(f"{name} {at:#x}: writes into the loader")
            elif where in FLASH_CONTROL and where != FLASH_SPEED and name not in rules.flash_writers:
                problems.append(f"{name} {at:#x}: must not touch the flash controller")
            elif where >= 0x40000000 and where not in rules.registers:
                problems.append(f"{name} {at:#x}: writes register {where:#x}, which isn't on the list")
            if target == "motor" and where in STAGE and name not in STAGE_WRITERS:
                problems.append(f"{name} {at:#x}: must not touch the power stage")
            if where == 0x40022014 and value not in rules.pages and not (
                    value is None and name in rules.pointer_erasers):
                problems.append(f"{name} {at:#x}: may erase a page that isn't ours")
            if where == 0x40022010 and value is not None and value & 0x34:
                problems.append(f"{name} {at:#x}: erases everything or changes the option bytes")
    for missing in sorted(rules.must_see - seen):
        problems.append(f"never saw a write to {missing:#x}, so this check proves nothing")

    calls: dict[str, set[str]] = {}
    for f in code:
        inside = range(f.start, (f.code[-1][0] if f.code else f.start) + 1)
        for at, what, rest in f.code:
            if what == "blx" or what == "bx" and rest != "lr" or what in ("mov", "ldr") and rest.startswith("pc") and not _returns(what, rest):
                problems.append(f"{f.name} {at:#x}: jumps through a pointer")
            if (what == "bl" or JUMP.match(what)) and (to := _target(rest)) is not None and (what == "bl" or to not in inside):
                if to not in by_start:
                    problems.append(f"{f.name} {at:#x}: jumps into the middle of another function")
                else:
                    calls.setdefault(f.name, set()).add(by_start[to].name)
    frames = {f.name: _frame(f) for f in code}

    def deepest(name: str, above: tuple[str, ...] = ()) -> tuple[int, list[str]]:
        if name in above:
            problems.append(f"{name} calls itself through {' > '.join(above[above.index(name):])}")
            return 0, [name]
        below = max((deepest(n, (*above, name)) for n in calls.get(name, ())), default=(0, []))
        return frames[name] + below[0], [name, *below[1]]

    stack, path = deepest("reset_handler")
    ends = {n.split()[2]: int(n.split()[0], 16) for n in _tool("nm", str(elf)).splitlines() if len(n.split()) == 3}
    static_ram = ends["_bss_end"] - 0x20000000
    fault = sum(deepest(name)[0] + rules.saved_by_chip for name in rules.interrupts)
    if static_ram + stack + fault > rules.ram:
        problems.append(f"needs {stack + fault} bytes of stack, but only {rules.ram - static_ram} are left")
    return Result(list(dict.fromkeys(problems)), len(seen), unknown, stack + fault, path, static_ram)


def main(folder: Path) -> int:
    failed = 0
    for target, rules in RULES.items():
        r = check(folder / f"{target}.elf", target)
        print(f"{target}: {'FAILED' if r.problems else 'ok'}. {r.known} registers written, {r.unknown} stores not followed. "
              f"RAM: {r.static_ram} bytes fixed, {r.stack} of stack at most, {rules.ram - r.static_ram - r.stack} spare.")
        print(f"  deepest calls: {' > '.join(r.path)}")
        for problem in r.problems:
            print(f"  {problem}")
        failed |= bool(r.problems)
    return failed


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(Path(sys.argv[1])))
