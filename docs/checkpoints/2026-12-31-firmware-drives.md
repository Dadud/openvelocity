# 2026-12-31: firmware, drives, update faults and a faster virtual wheel

- **Branch:** `claude/project-thread-fp5up5`
- **Author:** claude-agent

Simulation only. Nothing was sent to a wheel.

## Findings

- EV-215: 16 update faults for each guess about the loader. [The table](../protocol/firmware-update.md#every-way-it-can-go-wrong).
- EV-216: how much of our programs the simulation runs, and which planted bugs the tests miss.
- EV-217: 22 drives without a missed millisecond.
- EV-220: the install tool finds its way over USB alone, also after a power cut.
- EV-218: **a game that freezes leaves its last force on, and a frozen or jumped position goes unnoticed.**

## Changed

- `vwheel/drives.py` and `drives.html`: drives, measurements, graphs and a replaying dashboard. `--against` compares
  two builds, `--recording` plays a BeamNG recording.
- `vwheel/blocks.py`: runs of common instructions are translated once. EV-219 says how that was checked.
- `vwheel/faults.py`, `vwheel/coverage.py`, `tools/mutate.py`.
- `installer.py`: inspect, settings backup, a check of the build, a report. `vwheel/install.py` runs it on the virtual wheel.
- The [backlog](../backlog.md) now lists what is left of the owner's brief, phase by phase.

## Verified

- All 22 drives ran. After that the game's force was changed to follow the reported position, and the two sensor
  drives and the crash were run again.
- `--against` with an older build of our firmware. The three drives compared gave nearly the same numbers.

## Open

- What to do about EV-218: B-16.
- Every number about the motor, supply and hands is a guess, so the graphs compare builds only.
- The stock programs have not run on the virtual wheel yet: B-01. Needs the private files.
