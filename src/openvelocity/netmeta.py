""".NET managed-assembly reconnaissance (offline, dnfile-based).

Extracts FACTS only — table counts, P/Invoke imports, type/method NAME matches,
and ldstr string literals referenced by update-related methods. No decompiled
source is produced or published. Requires the optional 'dnfile' dependency.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

DEFAULT_NAME_FILTER = r"(?i)(download|update|firmware|flash|uiversion|loaduiversion|hid|report|capture|device)"
DEFAULT_STRING_FILTER = r"(?i)(\.bin|https?://|firmware|md5|version|update|download|hid|report|flash)"


def inspect_assembly(path: str | Path, name_filter: str = DEFAULT_NAME_FILTER) -> dict:
    """Table facts: counts, P/Invoke imports, name-matched types/methods, resources."""
    import dnfile

    pe = dnfile.dnPE(str(path))
    md = pe.net.mdtables
    out: dict = {
        "file": Path(path).name,
        "size": Path(path).stat().st_size,
        "pinvoke": [],
        "types_matched": [],
        "methods_matched": [],
        "type_count": len(md.TypeDef.rows) if md.TypeDef else 0,
        "method_count": len(md.MethodDef.rows) if md.MethodDef else 0,
        "resources": [],
    }
    if md.ImplMap:
        for r in md.ImplMap.rows:
            try:
                scope = r.ImportScope.row.Name if r.ImportScope and r.ImportScope.row else "?"
            except Exception:
                scope = "?"
            out["pinvoke"].append({"import": str(r.ImportName), "scope": str(scope)})
    name_re = re.compile(name_filter)
    if md.TypeDef:
        for r in md.TypeDef.rows:
            full = f"{r.TypeNamespace}.{r.TypeName}".strip(".")
            if name_re.search(full):
                out["types_matched"].append(full)
    if md.MethodDef:
        for r in md.MethodDef.rows:
            n = str(r.Name)
            if name_re.search(n):
                out["methods_matched"].append(n)
    if md.ManifestResource:
        for r in md.ManifestResource.rows:
            out["resources"].append(str(r.Name))
    out["types_matched"].sort()
    out["methods_matched"].sort()
    return out


def _parse_il_header(pe, rva: int) -> tuple[int, int] | None:
    """Return (code_offset_in_stream_start_rva, code_size) or None for non-IL."""
    try:
        head = pe.get_data(rva, 12)
    except Exception:
        return None
    if not head or len(head) < 12:
        return None
    b0 = head[0]
    if b0 & 3 == 2:  # tiny header
        return (rva + 1, b0 >> 2)
    if b0 & 3 == 3:  # fat header
        header_size = ((head[1] >> 4) & 0xF) * 4
        if header_size < 12:
            return None
        code_size = int.from_bytes(head[4:8], "little")
        return (rva + header_size, code_size)
    return None  # native/abstract/runtime stubs


def method_calls(path: str | Path, method_filter: str, max_methods: int = 4000) -> dict:
    """List statically encoded call sites for selected fully qualified methods."""
    return method_string_xrefs(path, method_filter, max_methods=max_methods, _call_mode=True)


def method_string_xrefs(
    path: str | Path,
    method_filter: str = r"(?i)(download|update|flash|loaduiversion|firmware)",
    string_filter: str = DEFAULT_STRING_FILTER,
    max_methods: int = 4000,
    *, _call_mode: bool = False,
) -> dict:
    """Map update-related methods -> ldstr literals they reference.

    Decode CIL instruction boundaries. This is static evidence, not execution:
    unreachable instructions can contain literals, and redirects are not followed."""
    import dnfile
    from dncil.cil.body.reader import CilMethodBodyReaderBytes
    from dncil.cil.error import MethodBodyFormatError

    t0 = time.time()
    pe = dnfile.dnPE(str(path))
    md = pe.net.mdtables
    rows = md.MethodDef.rows if md.MethodDef else []
    # dnfile resolves each TypeDef.MethodList into MethodDef index objects.
    owner: dict[int, str] = {}
    nested = {}
    if _call_mode and getattr(md, "NestedClass", None):
        nested = {id(n.NestedClass.row): n.EnclosingClass.row for n in md.NestedClass.rows}
    if md.TypeDef:
        for td in md.TypeDef.rows:
            name = f"{td.TypeNamespace}.{td.TypeName}".strip(".")
            parent = nested.get(id(td))
            seen = {id(td)}
            while parent is not None and id(parent) not in seen:
                seen.add(id(parent))
                name = f"{parent.TypeNamespace}.{parent.TypeName}".strip(".") + "+" + name
                parent = nested.get(id(parent))
            for method in td.MethodList or ():
                if 1 <= method.row_index <= len(rows):
                    owner[method.row_index] = name

    m_re = re.compile(method_filter)
    s_re = re.compile(string_filter)
    hits: dict[str, list[str]] = {}
    calls = {}
    scanned = 0
    decode_failures = []
    for rid, r in enumerate(rows, start=1):
        name = str(r.Name)
        qualified = f"{owner.get(rid, '?')}::{name}"
        if not m_re.search(qualified if _call_mode else name):
            continue
        if scanned >= max_methods:
            break
        rva = getattr(r, "Rva", 0) or 0
        if not rva:
            continue
        parsed = _parse_il_header(pe, rva)
        if parsed is None:
            continue
        start, size = parsed
        if size <= 0 or size > 1 << 20:
            continue
        try:
            code = pe.get_data(start, size)
        except Exception:
            continue
        key = f"0x{0x06000000 | rid:08x} {qualified}"
        edges = []
        scanned += 1
        found: set[str] = set()
        reader = CilMethodBodyReaderBytes(code)
        try:
            if len(code) != size:
                raise MethodBodyFormatError("truncated CIL body")
            while reader.tell() < size:
                ins = reader.read_instruction(reader.tell())
                if _call_mode:
                    if ins.opcode.name in {"call", "callvirt", "newobj"}:
                        token = ins.operand
                        target = None
                        if token.table == 6 and 1 <= token.rid <= len(rows):
                            target = f"{owner.get(token.rid, '?')}::{rows[token.rid - 1].Name}"
                        elif token.table == 10:
                            refs = getattr(md, "MemberRef", None)
                            if refs and 1 <= token.rid <= len(refs.rows):
                                ref = refs.rows[token.rid - 1]
                                parent = getattr(ref.Class, "row", None)
                                ns = getattr(parent, "TypeNamespace", "")
                                typ = getattr(parent, "TypeName", "?")
                                target = f"{ns}.{typ}".strip(".") + f"::{ref.Name}"
                        edges.append({"il_offset": ins.offset, "opcode": ins.opcode.name,
                                      "token": f"0x{token.value:08x}", "target": target})
                    continue
                if ins.opcode.name != "ldstr" or ins.operand.table != 0x70:
                    continue
                us = pe.net.user_strings.get(ins.operand.rid)
                value = getattr(us, "value", None)
                if isinstance(value, str) and s_re.search(value):
                    found.add(value)
        except MethodBodyFormatError:
            decode_failures.append(key)
            continue
        if _call_mode:
            calls[key] = edges
        if found:
            hits[key] = sorted(found)[:24]

    return {
        "file": Path(path).name,
        "method_rows": len(rows),
        "methods_scanned": scanned,
        **({"calls": calls} if _call_mode else {"methods_with_hits": len(hits), "hits": hits}),
        "elapsed_s": round(time.time() - t0, 2),
        "decode_failures": decode_failures,
        "limitations": ("static call sites in IL order; no control flow, execution order or dispatch inference"
                        if _call_mode else "instruction-aware ldstr scan, no CFG or runtime analysis"),
    }
