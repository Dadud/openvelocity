"""The Thumb interpreter against an independent one (Unicorn, built from QEMU).

Every "matches stock in simulation" result runs both programs on `thumb_sim`, so a mistake in
it could cancel out. This compares it with an implementation that shares none of its code:
random instructions, and every distinct instruction in our own compiled firmware. Unicorn is a
test tool only (decision 0008); without it these are skipped.
"""
from pathlib import Path
import random
import struct
import sys

import pytest

from openvelocity.thumb_sim import SimError, ThumbSim, Unsupported

uc = pytest.importorskip("unicorn")
cs = pytest.importorskip("capstone")
from unicorn import arm_const as arm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
from build import build, find_tool  # noqa: E402

CODE, DATA, SIZE = 0x08010000, 0x20004000, 0x2000
CORE = [arm.UC_ARM_REG_R0 + i for i in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
FLOATS = [arm.UC_ARM_REG_S0 + i for i in range(32)]
NOP = 0xBF00
EDGES = (0, 1, 0x7F, 0x80, 0xFF, 0x7FFF, 0x8000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF)


def is_nan(bits):
    return bits & 0x7FFFFFFF > 0x7F800000


def compare(rng, *words):
    """Run one instruction, or an IT block, on both. Returns what differs, or None if refused."""
    size = 2 * len(words)
    code = struct.pack(f"<{len(words)}H", *words) + struct.pack("<H", NOP) * 2048
    regs = [rng.choice((rng.getrandbits(32), rng.choice(EDGES), DATA + SIZE // 2 + 4 * rng.randrange(64), rng.randrange(40)))
            for _ in range(13)] + [DATA + SIZE // 2, 0x08010101]
    floats = [rng.choice((struct.unpack("<I", struct.pack("<f", rng.uniform(-1e4, 1e4)))[0], rng.getrandbits(32),
                          0, 0x3F800000)) for _ in range(32)]
    flags, memory = rng.randrange(16), bytearray(rng.randbytes(SIZE))
    for at in range(SIZE // 2, SIZE // 2 + 64, 4):  # what a return may find on the stack
        memory[at:at + 4] = struct.pack("<I", CODE + 0x101)

    ours = ThumbSim(code, CODE)
    ours.r = regs + [CODE]
    ours.s = list(floats)
    ours.n, ours.z, ours.c, ours.v = (bool(flags >> i & 1) for i in (3, 2, 1, 0))
    ours.ram.update(zip(range(DATA, DATA + SIZE), memory))
    try:
        ours.step()
        while ours._it:
            ours.step()
    except SimError:
        return None  # stopping loudly is allowed; a wrong answer is not

    other = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    other.ctl_set_cpu_model(arm.UC_CPU_ARM_CORTEX_M4)
    other.mem_map(0x06000000, 0x4000000)  # wide enough for every branch to land
    other.mem_map(0x20000000, 0x10000)
    other.mem_map(0xE000E000, 0x1000)
    other.mem_write(CODE, code)
    other.mem_write(DATA, bytes(memory))
    other.mem_write(0xE000ED88, struct.pack("<I", 0xF << 20))
    for register, value in zip(CORE + FLOATS, regs + floats):
        other.reg_write(register, value)
    other.reg_write(arm.UC_ARM_REG_XPSR, flags << 28 | 1 << 24)
    try:
        if words[0] >> 8 == 0xBF:
            other.emu_start(CODE | 1, CODE + size, count=8)
        else:
            other.emu_start(CODE | 1, 0xFFFFFFFE, count=1)
    except uc.UcError:
        return None  # it left the memory we mapped, or is no real instruction
    want = [other.reg_read(r) for r in CORE] + [other.reg_read(arm.UC_ARM_REG_PC) & ~1]
    differ = [f"r{i}: {a:#x}, should be {b:#x}" for i, (a, b) in enumerate(zip(ours.r, want)) if a != b]
    got = ours.n << 3 | ours.z << 2 | ours.c << 1 | ours.v
    if got != other.reg_read(arm.UC_ARM_REG_XPSR) >> 28:
        differ.append(f"flags {got:04b}")
    for i, register in enumerate(FLOATS):
        a, b = ours.s[i], other.reg_read(register)
        if a != b and not (is_nan(a) and is_nan(b)):
            differ.append(f"s{i}: {a:#x}, should be {b:#x}")
    if bytes(ours.ram[DATA + i] for i in range(SIZE)) != bytes(other.mem_read(DATA, SIZE)):
        differ.append("memory")
    return differ


def disassembler():
    return cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)


def check(rng, encodings, tries=1):
    md, checked, wrong = disassembler(), 0, []
    for words in encodings:
        found = next(md.disasm(struct.pack(f"<{len(words)}H", *words), CODE), None)
        if found is None or found.size != 2 * len(words) and words[0] >> 8 != 0xBF:
            continue
        # The manual leaves arithmetic on pc undefined in long instructions, so it proves nothing.
        if len(words) == 2 and ", pc" in found.op_str and not ("[pc" in found.op_str):
            continue
        name = f"{found.mnemonic} {found.op_str}"
        for _ in range(tries):
            result = compare(rng, *words)
            if result:
                wrong.append(f"{name} {[hex(w) for w in words]}: {result}")
            if result is not None:
                checked += 1
                break
    assert not wrong, f"{len(wrong)} differ:\n" + "\n".join(wrong[:10])
    return checked


def low(rng):
    return rng.randrange(13)


def random_wide(rng):
    """A 32-bit instruction whose register fields avoid sp and pc."""
    kind = rng.randrange(7)
    if kind == 0:  # modified immediate
        return 0xF000 | rng.randrange(2) << 10 | rng.randrange(32) << 4 | low(rng), rng.randrange(8) << 12 | low(rng) << 8 | rng.randrange(256)
    if kind == 1:  # plain immediate and bit fields
        return 0xF200 | rng.randrange(2) << 10 | rng.randrange(0, 32, 2) << 4 | low(rng), rng.randrange(8) << 12 | low(rng) << 8 | rng.randrange(256) & 0xDF
    if kind == 2:  # shifted register
        return 0xEA00 | rng.randrange(32) << 4 | low(rng), rng.randrange(8) << 12 | low(rng) << 8 | rng.randrange(16) << 4 | low(rng)
    if kind == 3:  # single load and store
        return 0xF800 | rng.randrange(32) << 4 | low(rng), low(rng) << 12 | rng.choice((rng.randrange(256), 0x900 | rng.randrange(64), 0xB00 | rng.randrange(64), 0xC00 | rng.randrange(64), low(rng)))
    if kind == 4:  # double load and store, tables, exclusives
        return 0xE840 | rng.randrange(2) << 8 | rng.randrange(2) << 7 | rng.randrange(4) << 4 | low(rng), low(rng) << 12 | low(rng) << 8 | rng.randrange(32)
    if kind == 5:  # multiply, divide, shifts by register, extends
        high = 0xFA00 | rng.randrange(32) << 4
        return high | (rng.choice((low(rng), 15)) if high < 0xFB00 else low(rng)), rng.choice((0xF000, low(rng) << 12)) | low(rng) << 8 | rng.choice((0, 0x10, 0x80, 0x90, 0xF0)) | low(rng)
    return 0xEE00 | rng.randrange(256), rng.randrange(16) << 12 | 0xA00 | rng.randrange(256) & ~0x10  # single precision


def test_random_short_instructions():
    rng = random.Random(1)
    # Blocks (BF..) have their own test below; branches out of the page can't be compared.
    words = (rng.randrange(0xE800) for _ in range(2500))
    assert check(rng, ((w,) for w in words if w >> 8 != 0xBF)) > 1200


def test_random_long_instructions():
    rng = random.Random(2)
    assert check(rng, (random_wide(rng) for _ in range(6000))) > 1500


def test_conditional_blocks():
    """Up to four conditional instructions, some of which change the flags."""
    rng = random.Random(3)
    blocks = []
    for _ in range(500):
        body = [rng.choice((0x2000 | rng.randrange(0x800), 0x2800 | rng.randrange(0x800), 0x1800 | rng.randrange(0x400)))
                for _ in range(rng.randrange(1, 5))]
        first = rng.randrange(14)
        mask = rng.randrange(1 << len(body) - 1) << 5 - len(body) | 1 << 4 - len(body)
        blocks.append((0xBF00 | first << 4 | mask, *body))
    assert check(rng, blocks) == 500


def test_widen_and_add():
    """SXTAH, UXTAH, SXTAB, UXTAB, and the four without adding (rn 15)."""
    rng = random.Random(6)
    blocks = [(0xFA00 | kind << 4 | rn, 0xF080 | rd << 8 | turn << 4 | rm) for kind in (0, 1, 4, 5) for turn in range(4)
              for rn, rd, rm in ((15, 0, 1), (1, 1, 2), (2, 1, 2), (3, 0, 1))]
    assert check(rng, blocks) == len(blocks)


@pytest.mark.parametrize("target", ["panel", "main", "motor"])
def test_every_instruction_in_our_firmware(target, tmp_path):
    if not find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    image = build(target, tmp_path).read_bytes()
    md, seen = disassembler(), set()
    md.skipdata = True
    for i in md.disasm(image[84 * 4:], CODE):
        if i.size in (2, 4) and i.mnemonic != ".byte" and i.id:
            seen.add(struct.unpack(f"<{i.size // 2}H", i.bytes))
    seen = sorted(w for w in seen if w[0] >> 8 != 0xBF)
    assert check(random.Random(4), seen, tries=40) > 0.985 * len(seen)   # left out: loads from before the code, which isn't there here


def test_the_comparison_notices_a_wrong_interpreter(monkeypatch):
    """A flag set wrongly, which is the kind of mistake that hides in a side-by-side run."""
    right = ThumbSim._add

    def wrong(self, a, b, carry, flags):
        out = right(self, a, b, carry, flags)
        if flags and a == b:
            self.v = not self.v
        return out

    monkeypatch.setattr(ThumbSim, "_add", wrong)
    rng = random.Random(5)
    with pytest.raises(AssertionError, match="flags"):
        check(rng, [(0x1800,)] * 5)  # adds r0, r0, r0


def test_look_alikes_are_refused_not_guessed():
    for words in ((0xE844, 0x6B7E), (0xE854, 0x6F00), (0xF908, 0x5702)):  # strex, ldrex, a NEON store
        with pytest.raises(Unsupported):
            sim = ThumbSim(struct.pack("<2H", *words), CODE)
            sim.r[4] = sim.r[8] = DATA
            sim.r[15] = CODE
            sim.step()
