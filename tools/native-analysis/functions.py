"""List the functions of a stock program, and match the functions of two builds.

Works on what MapImage.java exports (functions.tsv, pseudocode.c, listing.txt). The export holds vendor code, so it
stays in generated/. What this tool writes holds addresses, sizes, call lists and our own words only.

    python tools/native-analysis/functions.py list EXPORT IMAGE BASE arm|riscv [--names OLD.tsv]
    python tools/native-analysis/functions.py compare EXPORT_A IMAGE_A EXPORT_B IMAGE_B BASE arm|riscv
"""

import argparse
import collections
import difflib
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

COLUMNS = ("address", "size", "name", "role", "confidence", "args", "returns", "callers", "callees", "registers")
TARGET_OPS = re.compile(r"\b(gp|auipc|jal|jalr|c\.jal|c\.j|b\w+|c\.b\w+|j|call|tail|lui)\b")


@dataclass
class Function:
    address: int
    size: int
    callers: list
    callees: list
    lines: list = field(default_factory=list)  # instructions with addresses blanked
    shape: list = field(default_factory=list)  # the same with every number blanked
    literals: list = field(default_factory=list)
    source: str = ""


def _addresses(text):
    return [int(part.split(":")[-1], 16) for part in text.split(",") if re.fullmatch(r"(ram:)?[0-9a-fA-F]+", part)]


def _is_address(value):
    return value >> 24 in (0x20, 0x08, 0x1F)


def load(export, image, base, arch):
    """Read one export. The image is needed for the constants ARM code keeps between its functions."""
    export, data, functions, current = Path(export), Path(image).read_bytes(), {}, None
    for line in (export / "functions.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        address, size, _status, callers, callees = line.split("\t")
        function = Function(int(address.split(":")[-1], 16), int(size), _addresses(callers), _addresses(callees))
        functions[function.address] = function

    def constant(match):
        offset = int(match.group(1), 16) - base
        if not 0 <= offset <= len(data) - 4:
            return "[outside]"
        value = struct.unpack_from("<I", data, offset)[0]
        current.literals.append(value)
        return "[address]" if _is_address(value) else f"[={value:x}]"

    for line in (export / "listing.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("; @"):
            current = functions[int(line[3:].strip().split(":")[-1], 16)]
        elif line.strip():
            text = line.partition("  ")[2]
            if arch == "arm":
                text = re.sub(r"\[(0x[0-9a-f]{8})\]", constant, text)
                text = re.sub(r"\b0x0[0-9a-f]{7}\b", "target", text)
                shape = re.sub(r"#0x[0-9a-f]+|\[=[0-9a-f]+\]", "N", text)
            else:
                if TARGET_OPS.search(text) and not text.startswith(("ret", "c.jr")):
                    text = re.sub(r"-?0x[0-9a-f]+", "target", text)
                shape = re.sub(r"-?0x[0-9a-f]+", "N", text)
            current.lines.append(text)
            current.shape.append(shape)
    source = re.split(r"\n/\* @(\S+) \*/\n", (export / "pseudocode.c").read_text(encoding="utf-8"))[1:]
    for address, text in zip(source[::2], source[1::2]):
        functions[int(address.split(":")[-1], 16)].source = text
    return functions


def match(a, b):
    """{address in a: (address in b, how)}. How is 'same', 'numbers' (only numbers differ) or 'changed NN%'."""
    found, used = {}, set()

    def add(x, y, how):
        found[x] = (y, how)
        used.add(y)

    for key, how in (("lines", "same"), ("shape", "numbers")):
        groups = collections.defaultdict(lambda: ([], []))
        for side, functions in enumerate((a, b)):
            for address, function in functions.items():
                if address not in (used if side else found):
                    groups[tuple(getattr(function, key))][side].append(address)
        for code, (left, right) in groups.items():
            # Very short functions are alike by chance, so only a one-to-one pair counts.
            if left and right and (len(code) >= 4 or len(left) == len(right) == 1):
                for x, y in zip(sorted(left), sorted(right)):
                    add(x, y, how)
    while True:  # functions called by, or calling, a matched pair
        pairs = set()
        for x, (y, _) in found.items():
            for near_a, near_b in ((a[x].callees, b[y].callees), (a[x].callers, b[y].callers)):
                pairs |= {(p, q) for p in near_a if p in a and p not in found
                          for q in near_b if q in b and q not in used}
        scored = []
        for x, y in pairs:
            left, right = a[x].shape, b[y].shape
            if 3 * min(len(left), len(right)) >= max(len(left), len(right)):
                scored.append((difflib.SequenceMatcher(None, left, right, autojunk=False).ratio(), x, y))
        before = len(found)
        for ratio, x, y in sorted(scored, reverse=True):
            if ratio > 0.5 and x not in found and y not in used:
                same, numbers = a[x].lines == b[y].lines, a[x].shape == b[y].shape
                add(x, y, "same" if same else "numbers" if numbers else f"changed {ratio:.0%}")
        if len(found) == before:
            return found


def registers(function):
    """Peripheral blocks the function names, as 1 KB blocks. Only what the code spells out."""
    values = set(function.literals) | {int(v, 16) for v in re.findall(r"(?:0x|_)([4eE][0-9a-fA-F]{7})\b", function.source)}
    return sorted({v & ~0x3FF for v in values if 0x40000000 <= v < 0x40030000 or v >> 12 == 0xE000E})


def signature(function):
    head = re.sub(r"/\*.*?\*/", "", function.source, flags=re.DOTALL).partition("{")[0].strip()
    if not head:
        return "?", "?"
    inside = head[head.find("(") + 1:head.rfind(")")].strip()
    return str(0 if inside in ("", "void") else inside.count(",") + 1), "no" if head.startswith("void") else "yes"


def read_names(path):
    rows = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith(("#", "address\t")):
            address, _size, name, role, confidence = line.split("\t")[:5]
            rows[int(address, 16)] = (name, role, confidence)
    return rows


def rows(functions, names):
    """One row per function. The words come from `names`, everything else from the export."""
    for address, function in sorted(functions.items()):
        name, role, confidence = names.get(address, ("", "", "not read"))
        args, returns = signature(function)
        yield (f"{address:08x}", str(function.size), name, role, confidence, args, returns,
               ",".join(f"{c:x}" for c in function.callers), ",".join(f"{c:x}" for c in function.callees),
               ",".join(f"{r:x}" for r in registers(function)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("list")
    one.add_argument("export")
    one.add_argument("image")
    two = commands.add_parser("compare")
    for argument in ("export_a", "image_a", "export_b", "image_b"):
        two.add_argument(argument)
    for command in (one, two):
        command.add_argument("base", type=lambda text: int(text, 16))
        command.add_argument("arch", choices=("arm", "riscv"))
    one.add_argument("--names", help="an earlier list, to keep its names, roles and confidence")
    args = parser.parse_args(argv)
    if args.command == "list":
        names = read_names(args.names) if args.names else {}
        print("\t".join(COLUMNS))
        for row in rows(load(args.export, args.image, args.base, args.arch), names):
            print("\t".join(row))
        return 0
    a = load(args.export_a, args.image_a, args.base, args.arch)
    b = load(args.export_b, args.image_b, args.base, args.arch)
    found = match(a, b)
    taken = {y for y, _ in found.values()}
    print("address_a\taddress_b\thow\tsize_a\tsize_b")
    for x in sorted(a):
        y, how = found.get(x, (None, "only a"))
        print(f"{x:08x}\t{'' if y is None else f'{y:08x}'}\t{how}\t{a[x].size}\t{'' if y is None else b[y].size}")
    for y in sorted(set(b) - taken):
        print(f"\t{y:08x}\tonly b\t\t{b[y].size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
