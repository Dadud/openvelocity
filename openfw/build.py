"""Build our firmware. Needs arm-none-eabi-gcc (Ubuntu: gcc-arm-none-eabi; Windows: MSYS2 UCRT64).
The radio and rim programs, for simulation only, also need riscv64-unknown-elf-gcc (Ubuntu: gcc-riscv64-unknown-elf).

    python openfw/build.py OUTPUT_DIR
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SHARED = ["-Os", "-std=gnu11", "-ffreestanding", "-nostdlib",
          "-fno-tree-loop-distribute-patterns", "-ffunction-sections", "-Wl,--gc-sections",
          "-Wl,--build-id=none", "-Wall", "-Wextra", "-Werror"]
FLAGS = ["-mcpu=cortex-m3", "-mthumb", "-mno-unaligned-access", *SHARED]
FLOAT_FLAGS = ["-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard", "-mno-unaligned-access", "-ffp-contract=off", "-fno-jump-tables", "-Wdouble-promotion", *SHARED]
RISCV_FLAGS = ["-march=rv32imac_zicsr", "-mabi=ilp32", "-mno-relax", *SHARED]
RISCV = "riscv64-unknown-elf"


def find_tool(name: str) -> str | None:
    return shutil.which(name) or shutil.which(name, path="C:/msys64/ucrt64/bin")


def with_check(program: bytes) -> bytes:
    """Add the number main/recovery.c compares the program with."""
    assert len(program) % 4 == 0
    total = 0x811C9DC5
    for i in range(0, len(program), 4):
        total = (total ^ int.from_bytes(program[i:i + 4], "little")) * 0x01000193 & 0xFFFFFFFF
    return program + total.to_bytes(4, "little")


def curves(out: Path) -> None:
    """The pedals' curves as tables: what 0 to 1023 becomes, 0 to 65535. Powers and ranges as stock's (EV-367)."""
    def single(x: float) -> float:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    text = ["/* Made by build.py. */"]
    for name, power in (("slow", 2.5), ("quick", 0.45), ("brake", 0.2)):
        table = [int(single(single(single(i / 1023) ** power) * 65535)) for i in range(1024)]
        text.append(f"static const u16 curve_{name}[1024] = {{{', '.join(map(str, table))}}};")
    (out / "curves.h").write_text("\n".join(text) + "\n", encoding="utf-8")


def build(target: str, out: Path) -> Path:
    """Compile one chip's program and return the path of its raw image."""
    gcc, objcopy = find_tool("arm-none-eabi-gcc"), find_tool("arm-none-eabi-objcopy")
    if not gcc or not objcopy:
        raise FileNotFoundError("arm-none-eabi-gcc not found")
    # The MSYS2 build finds its libraries through PATH.
    env = {**os.environ, "PATH": str(Path(gcc).parent) + os.pathsep + os.environ.get("PATH", "")}
    source, elf, image = HERE / target, out / f"{target}.elf", out / f"{target}.bin"
    out.mkdir(parents=True, exist_ok=True)
    # The motor chip is another kind and starts in its own way; only the register names are shared.
    parts = {"pedals": ["common", "plug"], "motor": []}.get(target, ["common"])
    if target == "pedals":
        curves(out)
    subprocess.run([gcc, *(FLOAT_FLAGS if target == "motor" else FLAGS), "-T", str(source / f"{target}.ld"), "-I", str(source), "-I", str(out),
                    *(f"-I{HERE / part}" for part in sorted({"common", *parts})),
                    *map(str, sorted([*source.glob("*.c"), *(c for part in parts for c in (HERE / part).glob("*.c"))])), "-o", str(elf)], check=True, env=env)
    subprocess.run([objcopy, "-O", "binary", str(elf), str(image)], check=True, env=env)
    if target in ("main", "pedals"):
        image.write_bytes(with_check(image.read_bytes()))
    return image


def build_riscv(target: str, out: Path) -> Path:
    """Compile the program for the base's radio chip or the rim's: RISC-V, and both use the radio driver in `air`."""
    gcc, objcopy = find_tool(f"{RISCV}-gcc"), find_tool(f"{RISCV}-objcopy")
    if not gcc or not objcopy:
        raise FileNotFoundError(f"{RISCV}-gcc not found")
    source, elf, image = HERE / target, out / f"{target}.elf", out / f"{target}.bin"
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([gcc, *RISCV_FLAGS, *(["-DCH32V208"] if target == "rim" else []), "-T", str(source / f"{target}.ld"),
                    "-I", str(source), "-I", str(HERE / "air"), "-I", str(HERE / "plug"), str(HERE / "air" / "air.c"),
                    *([str(HERE / "plug" / "usb.c")] if target == "rim" else []),
                    *map(str, sorted([*source.glob("*.S"), *source.glob("*.c")])), "-o", str(elf)], check=True)
    subprocess.run([objcopy, "-O", "binary", str(elf), str(image)], check=True)
    return image


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    for name in ("panel", "main", "pedals", "motor"):
        made = build(name, Path(sys.argv[1]))
        print(f"{made}: {made.stat().st_size} bytes" + (", simulation only" if name in ("pedals", "motor") else ""))
    if find_tool(f"{RISCV}-gcc"):
        for name in ("radio", "rim"):
            made = build_riscv(name, Path(sys.argv[1]))
            print(f"{made}: {made.stat().st_size} bytes, simulation only")
    else:
        print(f"radio, rim: left out, {RISCV}-gcc not found")
