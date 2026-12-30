# Protocol checkpoint — input report decoder and read-only reader

Date: 2026-12-30 · Branch: `protocol/race-report-reader` · Author: Claude (AI agent, for the owner)

- Added: `race_reports.py` decodes report `0x01` and the `67 81 01` heartbeat from the
  [report layouts](../protocol/tuner-report-layouts.md); `wheel.py` finds the wheel and
  yields its input reports; `hid_windows.py` holds the Windows calls.
- Changed: `tools/hid-inspector/read_caps.py` and `read_input.py` use the shared code. A
  read that completes while it is being cancelled is now kept instead of dropped.
- Safety: the device is opened with query or GENERIC_READ access only. Nothing requests a
  report; the heartbeat arrives on its own.
- Verified: synthetic tests, plus the private idle capture (EV-062), which decodes to base
  1.92, display 1.20 and pedals 1.04 in every frame.
- Open: the refactored Windows reader has not been run on a connected wheel (it was
  unplugged). Which control moves which field still needs the owner. No evidence rows added.
