# 2027-01-01: front page and tidy docs

Asked for by the owner: a new front page with their Discord at the top, and tidier documentation.

- README rewritten for people who own the wheel. It said our firmware had never run on a wheel; 0.1.0 has (EV-347). Same mistake fixed in `openfw/README.md` and the changelog.
- The tool details moved to [using the tools](../using-the-tools.md). [The start page](../README.md) is grouped by reader, and a test checks that every page is on it.
- Four closed documents moved to [history](../history/README.md). Evidence rows that name their old paths are left as written.
- Roadmap, status and package pages brought up to date with the radio, rim and pedals programs.
- The two pictures in `docs/images/` are our own screen design, drawn by `tools/dashboard/build_skin.py`, with nothing of the maker's.

**Checked:** `tests/test_docs.py` passes, and every link to a heading leads to one.

**Open:** the repository's description, topics and wiki can only be changed by the owner.
