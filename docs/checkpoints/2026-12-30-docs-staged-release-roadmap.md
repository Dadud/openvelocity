# Docs checkpoint — staged release roadmap

Date: 2026-12-30 · Branch: `docs/release-roadmap` · Author: Claude (AI agent, for the owner)

- Changed: `ROADMAP.md` rewritten as staged releases (v0.1 read-only companion, then game
  telemetry, presets, on-wheel skins and LEDs, our own updater, per-component firmware,
  motor control last). Added decision 0002. The detailed roadmap gains a note on its role
  and its old milestone list now points to `ROADMAP.md`.
- Changed: `docs/STATUS.md` priorities now lead with v0.1 work that needs no capture;
  removed a log-style section and a broken heading that had crept in; evidence count
  updated to EV-072.
- Changed: `docs/hardware-matrix.md` base row now notes the ARM USB-facing container
  (EV-064, EV-070 to EV-072). New `telemetry` area in the code map and issue template.
- No evidence rows added. No code changed.
- Verified: test suite passes (see PR); archive check not run (no archive here).
- Open: write path design, capture container v2 and converter, CI for Python 3.10 are
  separate branches.
