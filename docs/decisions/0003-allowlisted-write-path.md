# Decision 0003 — One allowlisted write path, designed before any write exists

Date: 2026-12-30 · Status: **accepted by the owner** on 2026-12-31, with the
addition on our own firmware in point 2. It permits no write by itself: Gate 2 and point 7 still apply

## Context

The release plan (decision 0002) reaches presets in v0.3, on-wheel skins and LEDs in v0.4
and our own updater in v0.5. All of them write to the wheel. Today the package has no
write path, and [safety](../safety.md) forbids one until the roadmap gates are met. If the
first write is added under deadline pressure, it will be shaped by the first feature that
needs it. This record fixes the shape first, so every later write goes through the same
checks.

## Decision

1. **One module writes, nothing else can.** All host-to-device traffic goes through a
   single future module (working name `openvelocity.writer`). Every other module stays
   read-only. `tests/test_no_write_paths.py` fails if any other file names a device write
   API; the writer's path is added to its allowlist only in the PR that brings the first
   approved entry.
2. **Allowlist, not blocklist.** A write is possible only if it matches a typed entry:
   report type and ID, exact length, every field with its allowed range, and the evidence
   IDs showing the stock Tuner sends exactly this in a normal settings flow. Anything
   that doesn't match is refused before it reaches the transport. **For a wheel that runs our
   own firmware**, whose messages the Tuner never sends, the proof is our source and tests that run
   the compiled firmware on the simulated wheel, and the wheel must first pass
   [decision 0009](0009-recognising-our-firmware.md)'s check.
3. **Never on the list,** whatever the evidence: motor, torque, current or protection
   settings; calibration; update or bootloader entry; flash erase or write; anything that
   touches console authentication. The updater (v0.5) gets its own review and its own
   gate (Gate 4).
4. **The device must match.** Before any write: VID/PID, a report-descriptor fingerprint
   and the reported firmware versions must match the values the entry was proven on.
   Unknown boards or versions are refused (Gate 2).
5. **Read, back up, preview, confirm.** The writer first reads the current values and
   saves a local backup, shows the bytes it would send (dry run is the default), and
   writes only after an explicit confirmation in that session. No writes at startup or on
   connect. One write in flight, bounded retries, a timeout, and a stop on any unexpected
   reply.
6. **Simulator first.** A virtual device with state and fault injection (timeout,
   disconnect, malformed reply, stale version) runs every writer test in CI. Hardware
   tests are owner-run, on spare hardware first where the roadmap requires it.
7. **Each new entry is its own PR,** labeled `safety`, with its evidence rows, simulator
   tests and an owner-run restore test, and merged only by the owner.

## Consequences

- v0.3 work can start on the simulator and the allowlist format before the capture
  arrives, without any device access.
- Contributors can't add a write by accident; CI stops it.
- Adding a setting is slower than calling `hid_write`, on purpose.

## Open question

Point 3 rules out force settings. Our settings report carries the player's strengths for force, spring and damping
(0 to 100%, as in stock's own menu) in the same message as everything else. So **it can't be an entry as it stands.**
Either those strengths stay on the wheel's own screen and the app can't change them, or the owner allows them
explicitly. To be asked with the first entry for our firmware.

**Answered on 2027-01-01:** the owner allows them, 0 to 100% ([decision 0016](0016-test-release-and-the-app.md)).
