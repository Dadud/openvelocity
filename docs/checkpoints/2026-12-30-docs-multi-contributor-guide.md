# Docs checkpoint — guidance for parallel contributors and agents

Date: 2026-12-30 · Branch: `docs/multi-contributor-guide` · Author: Claude (AI agent, for the owner)

- Changed: split `docs/STATUS.md` into a one-page snapshot and moved the earlier session
  log, unchanged apart from fixing doubled `## ##` headings and a heading repeated eight
  times, to `docs/checkpoints/2026-12-30-phase0-to-component-peripherals.md`.
- Added: `docs/code-map.md`, `docs/checkpoints/README.md`, `CLAUDE.md` (imports
  `AGENTS.md`), a **Work item** issue template, and records fields in the PR template.
- Rewrote `CONTRIBUTING.md` and extended `AGENTS.md` with claiming, branch naming, evidence
  ID and checkpoint rules. Replaced the hard-coded archive path in `AGENTS.md` with the
  configured one.
- Updated `README.md` and `CHANGELOG.md` with the display, Tuner-resource and native work
  merged after 0.0.1.
- Added `tests/test_docs.py`: evidence IDs unique and well formed; checkpoint file names.
- No evidence rows added. No code behavior changed.
- Verified: 89 tests pass; synthetic replay runs. Archive check not run (no archive here).
- Open: `tools/dashboard/build_demo.py` needs Pillow (in no extra) and hard-codes the
  archive path. `docs/evidence.tsv` has two 9-column rows and some rows with values in
  the confidence column that aren't confidence labels; left as is under the append-only rule.
