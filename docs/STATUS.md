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
| Last verified | 89 tests pass; 37/37 archive entries match; evidence register up to EV-072 |
| Full history | [Checkpoint index](checkpoints/README.md) |

## Open blockers

- **No stock Tuner traffic captured yet.** USBPcap needs a reboot to activate on the
  development machine; starting a native USB ETW session from the shell was denied. Only
  an idle 24-frame read-only capture exists (EV-062). Blocks v0.3 and later, not v0.1.
- **No converter from a native USB capture to the project JSONL format,** and the JSONL
  container has no endpoint or setup-packet fields yet. See
  [the capture plan](protocol/capture-plan.md), step 5.
- **Physical control mapping for input report `0x01` is unverified.** The descriptor
  layout is known (EV-056); which field is steering, each pedal and each button needs a
  short owner-run, read-only session.
- **Unknown:** device-side authentication, bootloader entry, installed firmware versions,
  and the panel executable for the RMD display.

## Next priorities

Pick one of these or an open GitHub issue, and claim it before you start (see
[CONTRIBUTING](../CONTRIBUTING.md#picking-up-work)).

**Toward v0.1 (no capture needed)**

1. Input report `0x01` field decoder from the descriptor layout, with synthetic tests, and
   a read-only `monitor` command on top of the existing collector. (`protocol`, then `cli`)
2. Owner-run: move each control once with the monitor running and record which field
   moved. (Owner-run only.)
3. Linux device enumeration (sysfs or hidraw, read-only) next to the Windows path. (`protocol`)
4. `dash preview` command: render a skin package to an image using the existing encoders
   and parsers, plus the display modules in the CLI. (`display`, then `cli`)

**Toward v0.2 and v0.3**

5. Telemetry schema and a BeamNG OutGauge reader with recorded fixtures. (`telemetry`)
6. Capture container v2 (endpoint, transfer type, setup packet) and a USBPcap-to-JSONL
   converter, so the owner's first Tuner trace decodes right away. (`protocol`)
7. Owner-run: one short passive Tuner capture following the capture plan. (Owner-run only.)
