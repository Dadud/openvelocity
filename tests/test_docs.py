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


# Areas from docs/code-map.md. Checkpoint files are named YYYY-MM-DD-<area>-<topic>.md.
AREAS = {"archive", "image", "firmware", "native", "tuner", "protocol", "display", "telemetry", "cli", "docs", "ci"}
# Files written before the area rule existed; don't add to this list.
LEGACY_CHECKPOINTS = {
    "2026-12-30-phase0-to-component-peripherals.md",
    "2026-12-30-arm-usb-command-path.md",
}
CONFIDENCE_LEVELS = ("verified", "observed", "inferred", "unknown")
# Rows up to this ID predate the column checks below and are append-only history.
LAST_UNCHECKED_EVIDENCE = 72


def _checkpoint_files():
    return sorted(
        p.name for p in (ROOT / "docs" / "checkpoints").glob("*.md") if p.name != "README.md"
    )


def test_checkpoint_files_start_with_an_area():
    bad = []
    for name in _checkpoint_files():
        if name in LEGACY_CHECKPOINTS:
            continue
        area = name[len("YYYY-MM-DD-"):].split("-", 1)[0]
        if area not in AREAS:
            bad.append(name)
    assert not bad, f"checkpoint names must use an area from docs/code-map.md: {bad}"


def test_every_checkpoint_is_listed_in_the_index():
    index = (ROOT / "docs" / "checkpoints" / "README.md").read_text(encoding="utf-8")
    missing = [n for n in _checkpoint_files() if f"]({n})" not in index]
    assert not missing, f"add these to docs/checkpoints/README.md: {missing}"


def test_status_stays_a_snapshot():
    text = (ROOT / "docs" / "STATUS.md").read_text(encoding="utf-8")
    headings = [line for line in text.splitlines() if line.startswith("#")]
    assert not [h for h in headings if h.startswith("## #") or h.count("##") > 1], (
        f"malformed headings in STATUS.md: {headings}"
    )
    allowed = {"# STATUS", "## Where things stand", "## Open blockers", "## Next priorities"}
    extra = [h for h in headings if h not in allowed]
    assert not extra, (
        f"STATUS.md is a one-page snapshot; put history in docs/checkpoints/ instead: {extra}"
    )


def test_new_evidence_rows_are_complete():
    bad = []
    for line in (ROOT / "docs" / "evidence.tsv").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        m = re.fullmatch(r"EV-(\d{3,})", cols[0])
        if not m or int(m.group(1)) <= LAST_UNCHECKED_EVIDENCE:
            continue
        if len(cols) != 10:
            bad.append(f"{cols[0]}: {len(cols)} columns, expected 10")
            continue
        if not cols[6].strip().lower().startswith(CONFIDENCE_LEVELS):
            bad.append(f"{cols[0]}: confidence should start with one of {CONFIDENCE_LEVELS}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cols[8].strip()):
            bad.append(f"{cols[0]}: date should be YYYY-MM-DD")
    assert not bad, "evidence rows (see the column header in docs/evidence.tsv): " + "; ".join(bad)


def test_links_between_documents_work():
    """Only that the file exists. Private or generated files are never linked."""
    broken = []
    for page in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "openfw").glob("*.md")]:
        for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
            target = link.partition("#")[0]
            if target and not re.match(r"\w+:", target) and not (page.parent / target).exists():
                broken.append(f"{page.relative_to(ROOT).as_posix()}: {link}")
    assert not broken, broken


def test_every_page_is_on_the_start_page():
    """Folders with an index or a naming rule of their own only need the folder or that index listed."""
    docs = ROOT / "docs"
    start = (docs / "README.md").read_text(encoding="utf-8")
    own_index = {"checkpoints", "decisions", "history", "functions"}
    missing = [
        name for p in sorted(docs.rglob("*.md")) if p != docs / "README.md" and not own_index & set(p.parts)
        and f"]({(name := p.relative_to(docs).as_posix())})" not in start
    ]
    assert not missing, f"list these in docs/README.md: {missing}"


def test_assumptions_used_in_code_are_listed():
    listed = set(re.findall(r"^\| ([AU]-\d+) \|", (ROOT / "docs" / "assumptions.md").read_text(encoding="utf-8"), re.M))
    used = {name for path in (ROOT / "src").rglob("*.py") for name in re.findall(r"\bA-\d\d\b", path.read_text(encoding="utf-8"))}
    assert used and used <= listed, used - listed
