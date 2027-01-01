# CLI checkpoint — setting changes in monitor

Date: 2026-12-30 · Branch: `main` (owner's choice until v0.1 works) · Author: Claude (AI agent, for the owner)

- Added: `monitor` reports profile slot and setting changes the wheel announces by itself;
  `capture convert` wraps `usb_capture`.
- Verified: replaying the owner's panel recording shows T1, slot 0 to 1, and volume 5 to 6 to
  5 (EV-087). The Linux descriptor parser accepts the archived Race descriptor (EV-088).
- Setting names other than game volume come from the Tuner and are unconfirmed on hardware.
- Open: everything in the [wheel test list](../history/wheel-test-v0.1.md).
