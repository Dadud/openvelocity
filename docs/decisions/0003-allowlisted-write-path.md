# Decision 0003 — One allowlisted write path, designed before any write exists

Date: 2026-12-30 · Status: **proposed** (needs owner acceptance; nothing here permits a
write today)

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
   API; the writer's path is added to its allowlist only in the PR that accepts this
   record.
2. **Allowlist, not blocklist.** A write is possible only if it matches a typed entry:
   report type and ID, exact length, every field with its allowed range, and the evidence
   IDs showing the stock Tuner sends exactly this in a normal settings flow. Anything
   that doesn't match is refused before it reaches the transport.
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
