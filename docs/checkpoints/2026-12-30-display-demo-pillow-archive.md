# Display checkpoint — demo dashboard dependency and archive path

Date: 2026-12-30 · Branch: `display/demo-pillow-archive` · Author: Claude (AI agent, for the owner)

- Changed: `tools/dashboard/build_demo.py` finds the archive through `openvelocity.config`
  instead of a fixed `D:` path, and takes `--archive`, `--embedded` and `--out`. Pillow is
  declared in the `dashboard` and `dev` extras (decision 0004).
- Added: `tests/test_build_demo.py`, which builds the package from synthetic templates.
- Verified: see the pull request.
- Open: `config.py` still falls back to the owner's `D:` path when nothing is configured.
  Whether the panel accepts an authored package is unverified. No evidence rows added.
