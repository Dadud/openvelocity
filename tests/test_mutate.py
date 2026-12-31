"""The bug planter plants real bugs, and only in code."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mutate import mutants  # noqa: E402


def test_bugs_go_into_code_and_nowhere_else():
    source = 'x = 3  # 4 < 5\ny = "6 == 6"\nif x < 7 and y:\n    x = x + 1\n'
    found = list(mutants(source, python=True))
    assert {(line, what) for line, what, _ in found} == {
        (1, "3 became 4"), (3, "< became <="), (3, "7 became 8"), (3, "and became or"), (4, "+ became -"), (4, "1 became 2")}
    assert all(text != source and text.count("\n") == source.count("\n") for _, _, text in found)
    assert all("# 4 < 5" in text and '"6 == 6"' in text for _, _, text in found)


def test_c_statements_can_disappear_but_not_declarations():
    source = "/* a = 1; */\nvoid f(void)\n{\n    u32 i;\n    KR = 0xAAu;\n    p->q = i;\n}\n"
    removed = [text for _, what, text in mutants(source, python=False) if what == "statement removed"]
    assert len(removed) == 2
    assert not any("KR = 0xAAu;" in text and "p->q = i;" in text for text in removed)
    assert all("u32 i;" in text and "/* a = 1; */" in text for text in removed)
