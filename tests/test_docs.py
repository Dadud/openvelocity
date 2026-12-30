"""Guards for shared docs that parallel branches append to."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _evidence_ids():
    ids = []
    for line in (ROOT / "docs" / "evidence.tsv").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            ids.append(line.split("\t", 1)[0])
    return ids


def test_evidence_ids_are_well_formed():
    bad = [i for i in _evidence_ids() if not re.fullmatch(r"EV-\d{3,}", i)]
    assert not bad, f"malformed evidence IDs: {bad}"


def test_evidence_ids_are_unique():
    ids = _evidence_ids()
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    assert not dupes, (
        f"duplicate evidence IDs {dupes}: renumber your branch's new rows after the "
        "highest ID on main (see CONTRIBUTING.md#evidence-ids)"
    )


def test_checkpoint_files_follow_naming():
    folder = ROOT / "docs" / "checkpoints"
    bad = [
        p.name for p in folder.glob("*.md")
        if p.name != "README.md" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md", p.name)
    ]
    assert not bad, f"checkpoint files must be named YYYY-MM-DD-<area>-<topic>.md: {bad}"
