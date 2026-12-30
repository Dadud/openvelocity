#!/usr/bin/env python3
"""Scan Tuner IL for methods that build 0x41/0xFD write commands (read-only static)."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import dnfile
from dncil.cil.body import CilMethodBody
from dncil.cil.body.reader import CilMethodBodyReaderBytes
from dncil.cil.error import MethodBodyFormatError

DLL = Path("D:/Projects/velocityone-firmware/app-binaries/VelocityOneTuner.dll")


def method_owner(md, row_index, nested):
    for td in md.TypeDef.rows:
        for m in td.MethodList:
            if m.row_index == row_index:
                name = td.TypeNamespace + "." + td.TypeName if td.TypeNamespace else td.TypeName
                return name
    if row_index in nested:
        return f"<nested of {nested[row_index]}>"
    return "?"


def main() -> None:
    pe = dnfile.dnPE(str(DLL))
    md = pe.net.mdtables
    nested = {id(n.NestedClass.row): n.EnclosingClass.row for n in md.NestedClass.rows} if getattr(md, "NestedClass", None) else {}
    owners = {}
    for td in md.TypeDef.rows:
        ns = str(td.TypeNamespace)
        name = ns + "." + str(td.TypeName) if ns else str(td.TypeName)
        for m in td.MethodList:
            owners[m.row_index] = name

    results = []
    for idx, row in enumerate(md.MethodDef.rows, 1):
        if not row.ImplFlags.miIL or row.Flags.mdAbstract or row.Flags.mdRTSpecialName:
            continue
        try:
            rva = row.Rva
            if not rva:
                continue
            head = pe.get_data(rva, 12)
            b0 = head[0]
            if b0 & 3 == 2:
                off, size = rva + 1, b0 >> 2
            elif b0 & 3 == 3:
                hs = ((head[1] >> 4) & 0xF) * 4
                size = int.from_bytes(head[4:8], "little")
                off = rva + hs
            else:
                continue
            code = pe.get_data(off, size)
            body = CilMethodBody(CilMethodBodyReaderBytes(off, code))
        except (MethodBodyFormatError, Exception):
            continue
        # collect small-int loads and their neighbourhood
        consts = []
        for insn in body.instructions:
            op = str(insn.opcode)
            if op.startswith("ldc.i4"):
                try:
                    consts.append((insn.offset, int(insn.operand) if insn.operand is not None else {
                        "ldc.i4.0": 0, "ldc.i4.1": 1, "ldc.i4.2": 2, "ldc.i4.3": 3,
                        "ldc.i4.4": 4, "ldc.i4.5": 5, "ldc.i4.6": 6, "ldc.i4.7": 7,
                        "ldc.i4.8": 8, "ldc.i4.M1": -1}.get(op, 0)))
                except (TypeError, ValueError):
                    pass
        # find 0xFD or 0x41 with 0x67 within 6 constants of each other
        for i, (off_a, v_a) in enumerate(consts):
            if v_a in (0xFD, 0x41):
                window = [v for _, v in consts[max(0, i-4):i+6]]
                if 0x67 in window:
                    name = row.Name
                    owner = owners.get(idx, method_owner(md, idx, nested))
                    results.append((owner, name, hex(idx), window))
                    break

    seen = set()
    for owner, name, tok, window in results:
        key = (owner, name)
        if key in seen:
            continue
        seen.add(key)
        print(f"{tok} {owner}::{name}  window={window}")


if __name__ == "__main__":
    main()
