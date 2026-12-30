# Protocol checkpoint — Tuner report layouts and evidence corrections

Date: 2026-12-30 · Branch: `protocol/tuner-static-layouts`, on top of `protocol/usbpcap-converter` · Author: Claude (AI agent, for the owner)

- EV-073: installed base firmware reads as 1.92; supersedes the "version 4.02" in EV-027.
- EV-074: the idle heartbeat is the Tuner's device-state message; supersedes the EV-066 offsets.
- EV-075, EV-078: control and profile layouts from the Tuner's parsers. Observed statically.
- EV-076, EV-077: what the Tuner sends on connect, and the product IDs it treats as boot mode.
- Changed: added `docs/protocol/tuner-report-layouts.md`; revised the capture runbook; STATUS,
  hardware matrix, UI analysis, code map and changelog updated to match. No code changed.
- Verified: 105 tests pass on Python 3.14; 37/37 archive SHA-256 hashes match. Nothing was sent
  to the wheel.
- Open: no Tuner exchange has been captured, physical controls are unconfirmed, the effect of
  `67 41 20 02` is unknown, and the `USBPcapCMD` recording steps have not been run.
