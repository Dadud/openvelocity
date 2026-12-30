# CI checkpoint — Python 3.10 and docs checks

Date: 2026-12-30 · Branch: `ci/checks` · Author: Claude (AI agent, for the owner)

- Changed: CI matrix is now Python 3.10, 3.12 and 3.14 on Ubuntu and Windows; pushes run
  CI only on `main` and pull requests run once; a newer push cancels the older run.
  Added `.github/dependabot.yml` for the pinned actions.
- Changed: `config.py` reports a found `config.local.toml` as ignored on Python 3.10
  (no `tomllib`) instead of skipping it silently. New `tests/test_config.py`.
- Added docs checks in `tests/test_docs.py`: STATUS headings, checkpoint area names and
  index, and complete new evidence rows (after EV-072). The checks would have failed on
  the STATUS that was on `main` before the roadmap branch.
- Verified: 92 tests pass on Python 3.10 and 3.13 locally.
- Open: branch protection for `main` is a repository setting for the owner.
