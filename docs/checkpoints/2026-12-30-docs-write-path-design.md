# Docs checkpoint — write path design and no-write tripwire

Date: 2026-12-30 · Branch: `docs/write-path-design` · Author: Claude (AI agent, for the owner)

- Added: decision 0003 (proposed) sets the shape of any future write path: one module,
  typed allowlist with evidence, a never-list (motor, calibration, update, flash), device
  fingerprint match, backup and dry run first, simulator-first tests.
- Added: `tests/test_no_write_paths.py` fails if `src/` or `tools/` names a device write
  API. Removed an unused `GENERIC_WRITE` constant from `tools/hid-inspector/read_caps.py`
  (every handle there opens with access 0).
- Added: `SECURITY.md` for private safety reports; linked from `docs/safety.md`.
- Verified: test suite passes on Python 3.10 and 3.13.
- Open: the owner decides whether to accept decision 0003, and whether to turn on private
  vulnerability reporting in the repository settings.
