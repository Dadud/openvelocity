import json
import random

from openvelocity import capture


def _frame(direction, data: bytes, **extra):
    obj = {"dir": direction, "data": data.hex()}
    obj.update(extra)
    return json.dumps(obj)


def test_parse_valid_frames():
    text = "\n".join(
        [
            _frame("in", bytes([0x01, 0x02, 0x03]), ts=1.5, note="hello"),
            _frame("out", b""),
            _frame("feature", bytes(64)),
        ]
    )
    frames, errors = capture.parse_jsonl(text)
    assert errors == []
    assert len(frames) == 3
    assert frames[0].data == bytes([1, 2, 3])
    assert frames[0].ts == 1.5
    assert frames[0].report_id_guess() == 0x01
    assert frames[1].report_id_guess() is None


def test_parse_errors_are_collected_not_raised():
    bad_lines = [
        "not json at all",
        json.dumps({"dir": "sideways", "data": "00"}),  # bad direction
        json.dumps({"dir": "in", "data": "zzzz"}),  # bad hex
        json.dumps({"dir": "in"}),  # missing data
        json.dumps({"dir": "in", "data": 5}),  # wrong type
        json.dumps({"dir": "in", "data": "00" * 70000}),  # oversize
        "[1,2,3]",  # not an object
    ]
    frames, errors = capture.parse_jsonl("\n".join(bad_lines))
    assert frames == []
    assert len(errors) == len(bad_lines)
    assert all(isinstance(e.problem, str) for e in errors)


def test_fuzz_never_raises():
    rng = random.Random(1234)
    alphabet = '{}[]"abcdeinout,:0123456789abcdef \\'
    for _ in range(200):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 200)))
        capture.parse_jsonl(text)  # must not raise
    # random valid-ish hex payloads
    for _ in range(100):
        payload = bytes(rng.randrange(256) for _ in range(rng.randint(0, 64)))
        text = _frame(rng.choice(["in", "out", "feature"]), payload)
        frames, errors = capture.parse_jsonl(text)
        assert len(frames) + len(errors) == 1


def test_summarize_and_decode_lines():
    text = "\n".join(
        [_frame("in", b"\x06" + bytes(15)), _frame("in", b"\x06" + bytes(15)), _frame("out", b"\x04\x00")]
    )
    frames, _ = capture.parse_jsonl(text)
    summary = capture.summarize(frames)
    assert summary["frames"] == 3
    assert summary["by_direction"] == {"in": 2, "out": 1}
    assert summary["report_id_histogram_hypothesis"]["0x06"] == 2
    lines = capture.decode_lines(frames)
    assert len(lines) == 3
    assert lines[0].startswith("#   0 in")  # index right-aligned to width 4


def test_roundtrip_to_jsonl():
    text = _frame("in", b"\x01\x02", ts=0.5, note="n")
    frames, errors = capture.parse_jsonl(text)
    assert errors == []
    text2 = capture.to_jsonl(frames)
    frames2, errors2 = capture.parse_jsonl(text2)
    assert errors2 == []
    assert frames2[0].data == frames[0].data
    assert frames2[0].note == "n"
