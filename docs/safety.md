# Safety rules

The wheel base contains a **high-torque force-feedback motor**. These rules are binding
for any human or agent working on OpenVelocity.

## Absolute prohibitions (current phase)

1. No HID writes of any kind to the device, with one exception: the first install under
   [decision 0012](decisions/0012-first-install.md). Only `real_link.py` can do it, only the owner runs it with `--write`, and each run
   needs their own yes. The companion app opens that same tool, for the wheel's main chip, control panel and radio or for the pedals on their own USB plug, and may change the settings of a wheel that runs **our** firmware ([decision 0016](decisions/0016-test-release-and-the-app.md)). `writer.py`, `updater_sim.py` and `installer.py` build messages for a simulated wheel only.
2. No bootloader/update-mode entry, no erase/write/verify flashing commands, no forced
   flashing, no downgrade tricks, outside that same exception.
3. No configuration modification via vendor protocol (even "read-modify-write one field").
4. No current/torque commands, protection overrides, or automatic motor tests — not even
   "just a small one".
5. No attempts to bypass authentication or signature checks, device- or host-side.
6. Never experiment on the owner's production wheel as a first test target; separate bench
   hardware first (Phase 3/4/5 gates).

## Why these exist

- A wheel base can move with enough force to injure hands/fingers and damage itself;
  undocumented writes can disable end-stops, thermal limits, or watchdogs.
- Failed peripheral flashes can leave boards unbootable; no recovery route has been shown on real hardware ([recovery](recovery.md)).
- PS5/KD3 payloads are for comparison only — cross-flashing is destructive.

`tests/test_no_write_paths.py` fails CI if any other module or tool names a device write API.
Report safety problems privately, see [SECURITY](../SECURITY.md).

**A simulation never lifts a rule on this page.** It can show that something goes wrong, not that a wheel is safe.

## Path out of these prohibitions (roadmap gates)

- The shape of any future write path is set in
  [decision 0003](decisions/0003-allowlisted-write-path.md) (accepted; it permits no write by itself).

- Protocol writes become permissible only after: verified transaction understanding from
  owner-supplied captures, typed allowlisted reports, unit-tested parser, dry-run mode,
  and explicit owner approval for each real write (roadmap Gate 2/4).
- Motor-related development stays in simulation until an independent review validates:
  hardware power cutoff, emergency stop, watchdog behavior, disconnect-to-safe-state,
  sensor fault handling, thermal/current protections, mechanical fixture, and conservative
  operating limits (roadmap Gate 6 hard safety gate).
- Never rely on a software-only stop. Never enable torque-limit overrides.
