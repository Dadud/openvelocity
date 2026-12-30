import hashlib
import struct

from openvelocity.image_inspector import (
    arm_vector_candidate,
    compare_images,
    dgus_scan,
    entropy,
    extract_strings,
    riscv_jal_imm,
    riscv_trampoline,
)


def test_entropy_ordering():
    zeros = bytes(4096)
    rnd = bytes(range(256)) * 16  # uniform 256-symbol distribution -> max entropy
    assert entropy(zeros) == 0.0
    assert entropy(rnd) > 7.9


def test_arm_vector_candidate_positive():
    data = struct.pack("<II", 0x20006460, 0x08010305) + bytes(64)
    cand = arm_vector_candidate(data)
    assert cand is not None
    assert cand["initial_sp"] == "0x20006460"
    assert cand["reset_addr"] == "0x08010304"  # thumb bit stripped
    assert cand["load_base_hypothesis"] == "0x08010000"


def test_arm_vector_candidate_negative():
    assert arm_vector_candidate(b"\x00" * 64) is None
    # SP outside SRAM window
    data = struct.pack("<II", 0x10005000, 0x08010305)
    assert arm_vector_candidate(data) is None
    # reset outside flash window
    data = struct.pack("<II", 0x20001000, 0x20001005)
    assert arm_vector_candidate(data) is None
    assert arm_vector_candidate(b"abc") is None


def test_riscv_jal_decode_known_vectors():
    # Verified by hand from the field layout: jal x0, +0x3004
    assert riscv_jal_imm(0x0040306F) == 0x3004
    # jal x0, -4 (backward jump) — hand-encoded
    assert riscv_jal_imm(0xFFDFF06F) == -4
    # NOP (addi x0,x0,0) is not JAL
    assert riscv_jal_imm(0x00000013) is None


def test_riscv_trampoline():
    data = struct.pack("<I", 0x0040306F) + bytes(60)
    t = riscv_trampoline(data)
    assert t is not None
    assert t["target_offset"] == 0x3004
    assert "unknown" in t["confidence"]
    assert riscv_trampoline(b"\x13\x00\x00\x00" + bytes(60)) is None
    assert riscv_trampoline(b"") is None


def test_extract_strings_offsets():
    data = b"ab\thello_world\x00\x00" + "hello".encode("utf-16le") + b"\x00\x00"
    found = extract_strings(data, min_len=5)
    texts = {s["text"] for s in found}
    assert "hello_world" in texts
    assert "hello" in texts
    encs = {s["enc"] for s in found}
    assert "ascii" in encs and "utf16le" in encs


def test_dgus_scan_signature_and_walk():
    rec = bytes.fromhex("08001000aabbccdd")  # len=8, VP guess bytes [2:4]
    data = b"\x14DGUS_2\x10" + rec * 5
    scan = dgus_scan(data)
    assert scan["signature_ok"] is True
    assert scan["records_walked"] == 5
    assert scan["walk_complete"] is True
    assert scan["confidence"].startswith("signature observed")


def test_dgus_scan_bad_signature():
    scan = dgus_scan(b"\x14NOPE" + bytes(32))
    assert scan["signature_ok"] is False
    assert "records_walked" not in scan


def test_compare_images():
    a = bytes(32)
    b = bytes(16) + b"\xff" * 16
    r = compare_images(a, b)
    assert r["equal"] is False
    assert r["first_diff_offset"] == 16
    assert r["differing_bytes"] == 16
    assert compare_images(a, a)["equal"] is True
