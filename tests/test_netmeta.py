"""Synthetic CLR metadata and tiny CIL bodies; no vendor binaries required."""
import sys
from types import SimpleNamespace as NS

import pytest

from openvelocity.netmeta import method_string_xrefs


def test_xrefs_preserve_overloads_and_owning_types(monkeypatch):
    pytest.importorskip('dncil')  # the CIL reader is real; only dnfile is faked
    # The ldc.i8 operand contains a fake ldstr token; only real instructions count.
    def body(index):
        code = bytes([0x21, 0x72, 4, 0, 0, 0x70, 0, 0, 0, 0x26,
                      0x72, index, 0, 0, 0x70, 0x26, 0x2a])
        return bytes([len(code) << 2 | 2]) + code

    rows = [NS(Name='UpdateFirmware', Rva=0x100 * rid) for rid in (1, 2, 3)]
    types = [
        NS(TypeNamespace='Fixture', TypeName='Race', MethodList=[NS(row_index=1), NS(row_index=2)]),
        NS(TypeNamespace='Fixture', TypeName='Other', MethodList=[NS(row_index=3)]),
    ]
    memory = {row.Rva: body(rid) + bytes(12) for rid, row in enumerate(rows, 1)}

    def get_data(rva, length):
        offset = rva & 0xff
        return memory[rva - offset][offset:offset + length]

    fake = NS(get_data=get_data, net=NS(mdtables=NS(MethodDef=NS(rows=rows), TypeDef=NS(rows=types)),
                                        user_strings={i: NS(value=f'asset{i}.bin') for i in (1, 2, 3, 4)}))
    monkeypatch.setitem(sys.modules, 'dnfile', NS(dnPE=lambda _: fake))
    report = method_string_xrefs('synthetic.dll')
    assert report['methods_scanned'] == 3
    assert report['methods_with_hits'] == 3
    assert report['hits'] == {
        '0x06000001 Fixture.Race::UpdateFirmware': ['asset1.bin'],
        '0x06000002 Fixture.Race::UpdateFirmware': ['asset2.bin'],
        '0x06000003 Fixture.Other::UpdateFirmware': ['asset3.bin'],
    }


def test_direct_calls_keep_offsets_and_distinguish_unresolved_tokens(monkeypatch):
    pytest.importorskip('dncil')
    from openvelocity import netmeta

    # One real local call, one external call, and a token not present in metadata.
    code = bytes.fromhex('28 02000006 6f 0100000a 28 0200000a 2a')
    memory = bytes([len(code) << 2 | 2]) + code
    rows = [NS(Name='ReadVersion', Rva=1), NS(Name='LoadCachedVersion', Rva=0)]
    td = NS(TypeNamespace='Fixture', TypeName='Race', MethodList=[NS(row_index=1), NS(row_index=2)])
    ext = NS(Name='GetValue', Class=NS(row=NS(TypeNamespace='Fixture', TypeName='Store')))
    md = NS(MethodDef=NS(rows=rows), TypeDef=NS(rows=[td]), MemberRef=NS(rows=[ext]))
    fake = NS(get_data=lambda at, size: memory[at-1:at-1+size], net=NS(mdtables=md))
    monkeypatch.setitem(sys.modules, 'dnfile', NS(dnPE=lambda _: fake))
    result = netmeta.method_calls('synthetic.dll', r'Fixture\.Race::ReadVersion$')
    assert result['methods_scanned'] == 1
    assert result['calls']['0x06000001 Fixture.Race::ReadVersion'] == [
        {'il_offset': 0, 'opcode': 'call', 'token': '0x06000002', 'target': 'Fixture.Race::LoadCachedVersion'},
        {'il_offset': 5, 'opcode': 'callvirt', 'token': '0x0a000001', 'target': 'Fixture.Store::GetValue'},
        {'il_offset': 10, 'opcode': 'call', 'token': '0x0a000002', 'target': None},
    ]
