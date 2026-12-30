# STATUS

The current state of the project in one page. Read this first, then
[`docs/code-map.md`](code-map.md) to find the code for your area.

This file is a snapshot, not a log. Change it only when the current state changes (a gate
moves, a blocker clears, the priorities change, or the verified counts below go up). The
history of each piece of work goes in its own file under [`docs/checkpoints/`](checkpoints/),
so parallel branches don't edit the same lines.

## Where things stand

| | |
|---|---|
| Release | v0.0.1 developer preview |
| Phase | Phase 0 (evidence baseline) done; Phase 1 (passive protocol evidence) in progress |
| Gate 1 | Open. Needs a real, owner-approved passive Tuner trace and known report layouts |
| Hardware posture | Read-only. No device writes, flashing or motor tests (see [safety](safety.md)) |
| Last verified | 89 tests pass; 37/37 archive entries match; evidence register up to EV-070 |
| Full history | [Checkpoint log, 2026-12-29 to 2026-12-30](checkpoints/2026-12-30-phase0-to-component-peripherals.md), [ARM USB command path](checkpoints/2026-12-30-arm-usb-command-path.md) |

## Open blockers

- **No stock Tuner traffic captured yet.** USBPcap needs a reboot to activate on the
  development machine; starting a native USB ETW session from the shell was denied. Only
  an idle 24-frame read-only capture exists (EV-062).
- **No converter from a native USB capture to the project JSONL format.** See
  [the capture plan](protocol/capture-plan.md), step 5.
- **Unknown:** device-side authentication, bootloader entry, installed firmware versions,
  and the panel executable for the RMD display.

## Native checkpoint — ARM USB driver architecture

- EV-071: mapped the ARM USB stack structure (8-endpoint IRQ poll, state-machine handlers, SETUP dispatch, TX engine with per-endpoint data-source callbacks, BTABLE/PMA helpers). Heartbeat attribution to a specific callback is open, pending registration-site analysis or endpoint-attributed capture.
- Verified: 89 tests, 37/37 archive entries; checkpoint file `docs/checkpoints/2026-12-30-arm-usb-command-path.md` extended this stream.

## ## Next priorities (P1)## Next priorities (P1)

Pick one of these or an open GitHub issue, and claim it before you start (see
[CONTRIBUTING](../CONTRIBUTING.md#picking-up-work)).

1. Collect an owner-approved passive Tuner trace and use it to validate report IDs,
   lengths, and field layout before adding typed decoders. (Owner-run only.)
2. Keep static version/status findings separate from any captured transactions.
3. Map DGUS control-specific fields and validate descriptor-declared joystick usages
   against read-only input captures.
4. Rust `velocity-core` scaffolding decision record when transport work starts (Phase 1).
