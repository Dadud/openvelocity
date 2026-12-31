# 2026-12-31: firmware, the app recognises our firmware

- **Branch:** `claude/project-thread-1mgyeh`, on top of PR 12
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Changed

- Our main program describes itself in read-only report `0x50`, and its version is in the USB release number.
- The app checks that before it reads settings and before every save. `info`, `doctor` and the companion name our firmware on a
  connected wheel, by looking only. [Design](../decisions/0009-recognising-our-firmware.md).

## Verified

- EV-208, in simulation: the app recognises the compiled program on the virtual wheel, reads its settings, changes them and reads
  them back.
- A device with Turtle Beach's number, or one that looks different, is never asked anything.
- Four planted bugs were each caught: no check before a save, a report that can be written, a missing test-build mark, and one
  loosened length.

## Open

- The owner puts off the USB number until a release is near (O-08). They accepted decision 0003 on 2026-12-31; whether the app may set force strengths is open (O-04).
- Windows' own view of the new report lengths was worked out from the descriptor, not seen on a PC.
