# Checkpoint — 2026-12-30 — reconciliation audit and offline updater simulator

**Session:** 2026-12-30 (course-correction execution)
**Operator:** owner instruction; work performed by Hermes agent.

## Reconciliation audit

- Recent commits audited against decision 0005: companion-track work (monitor,
  doctor, info, input decode, confirmed controls) and firmware-track work
  (update sequence, part decompiles, write commands, ARM container) align;
  drift items were the Linux ecosystem survey (now deferred, kept as
  `docs/related-work.md`) and some documentation volume. Corrected going forward.
- `docs/protocol/firmware-update.md` reconciled: the image-check answer now
  reports the full-image scan (EV-104 supersedes the device-side half of
  EV-100), and the boot-mode entry section no longer attributes the `67 64`
  handler to the dispatcher's 0xa0 case (that attribution was unverified; the
  handler is unidentified).
- Decision 0002 was already marked superseded by the parallel session.

## Implemented

- `openvelocity.updater_sim`: deterministic virtual wheel + stock package
  validation + the four-part/tag update sequence with a never-flashed range.
- Fault matrix tests: happy path, interrupted transfer + resume, missing
  block at finish, corrupted block verification failure, wrong variant,
  disconnect + resume, erase-before-write, skipped-range untouched.
- `writer.py` draft safe-checkpointed earlier in the session (e86dca1).

## Verified

- Full suite: 206 passed / 2 skipped; archive 37/37. Simulator is
  deterministic (no randomness) and stdlib-only.
- Model correction found by the fault tests themselves: the stock flow sends a
  SHORT final block per part (e.g. 16 bytes in part 3) — write accepts
  1..56 and finish verifies exact bytes.

## Remains unknown

- Device-side authentication; erase/finish wire bytes; `67 64` device handler;
  installed rim version; panel kernel details.

## Blocked

- Wire confirmation of any transaction (owner-run capture, USBPcap reboot);
  spare hardware for recovery proof.

## Next concrete implementation task

- Wire `updater_sim` into the writer draft's future Gate-2 flow, or start T2
  (menu/panel-button handling) — owner picks.
