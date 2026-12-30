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
| Release | v0.0.1 developer preview. Next: **v0.1 read-only companion** ([roadmap](../ROADMAP.md)) |
| Research phase | Phase 0 (evidence baseline) done; Phase 1 (passive protocol evidence) in progress |
| Gate 1 | Open. Needs a real, owner-approved passive Tuner trace and known report layouts. v0.1 does not wait on it |
| Hardware posture | Read-only. No device writes, flashing or motor tests (see [safety](safety.md)) |
| Last verified | 105 tests pass; 37/37 archive entries match; evidence register up to EV-078 |
| Full history | [Checkpoint index](checkpoints/README.md) |

## Open blockers

- **No stock Tuner traffic captured yet.** USBPcap needs a reboot to activate on the
  development machine; starting a native USB ETW session from the shell was denied. Only
  an idle 24-frame read-only capture exists (EV-062). Blocks v0.3 and later, not v0.1.
- **Physical control mapping for input report `0x01` is unverified.** The Tuner's
  code names the axes and buttons ([report layouts](protocol/tuner-report-layouts.md),
  EV-075); a short owner-run, read-only session still has to confirm them.
- **Unknown:** device-side authentication, bootloader entry, the installed rim version, and
  the panel executable for the RMD display. Base reads as 1.92; the heartbeat gives display
  1.20 and, by inference, pedals 1.04 (EV-073, EV-074).

## Next priorities

Pick one of these or an open GitHub issue, and claim it before you start (see
[CONTRIBUTING](../CONTRIBUTING.md#picking-up-work)).

**Toward v0.1 (no capture needed)**

1. Input report `0x01` field decoder from the [report layouts](protocol/tuner-report-layouts.md), with synthetic tests, and
   a read-only `monitor` command on top of the existing collector. (`protocol`, then `cli`)
2. Owner-run: move each control once with the monitor running and record which field
   moved. (Owner-run only.)
3. Linux device enumeration (sysfs or hidraw, read-only) next to the Windows path. (`protocol`)
4. `dash preview` command: render a skin package to an image using the existing encoders
   and parsers, plus the display modules in the CLI. (`display`, then `cli`)

**Toward v0.2 and v0.3**

5. Telemetry schema and a BeamNG OutGauge reader with recorded fixtures. (`telemetry`)
6. Owner-run: the passive Tuner capture in the [capture runbook](protocol/capture-plan.md);
   the USBPcap and usbmon converter is ready for it. (Owner-run only.)
7. A `capture convert` CLI subcommand on top of `openvelocity.usb_capture`. (`cli`)
