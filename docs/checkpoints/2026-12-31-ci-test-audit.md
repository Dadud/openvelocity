# 2026-12-31: ci, audit of our tests

- **Branch:** `claude/project-thread-1mgyeh`
- **Author:** claude-agent

## Findings

- CI ran the simulated-chip tests three times, once per Python version, and waited 6 to 13 minutes for them. The app's own tests take
  about one minute.
- None of the five failed runs on record was caused by a Python version. Four were document checks, which failed everywhere; the
  fifth was a compiler difference, with two of its jobs cancelled before they finished.
- The oldest version still matters: Python 3.10 has no `tomllib`, so `config.py` takes another path there.
- 76 small bugs planted at random in 19 app modules: 50 noticed. Most of the rest change nothing important or are covered by the slow
  tests, which this run left out. Three gaps mattered and are closed: where each wheel setting is read, the borders of each program in the
  firmware file, and hiding the serial in device lists.
- `hid_windows.py`, the code that reads the real wheel on Windows, was never run by any test. A look at it found that device paths
  weren't masked.
- **34 tests that compare us with stock never run in CI**, because they need the owner's private files. A pass in CI doesn't
  mean "same as stock".

## Changed

- CI has five jobs instead of seven: the app on Windows with Python 3.10 and 3.14, and the firmware on Ubuntu once, in three parts. Pull
  requests that only change documents skip the firmware part. `main` always gets everything.
- No firmware test was removed. One test that could hardly fail now compares its result.

## Open

- The stock comparisons should be run on the owner's PC before a release: `python -m pytest -rs` with the archive configured.
- `hid_windows.py` is tested without a wheel only. Reading reports from a real one is still checked by hand.
