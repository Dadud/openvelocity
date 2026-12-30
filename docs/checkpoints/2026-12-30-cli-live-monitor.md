# CLI checkpoint — live input monitor

Date: 2026-12-30 · Branch: `cli/live-monitor` · Author: Claude (AI agent, for the owner)

- Added: `openvelocity monitor` prints steering, throttle, brake, clutch, paddles and
  buttons from input report `0x01`. `--raw` shows field values, `--seconds` stops it, and
  `--json` prints one object per change with every decoded field.
- Verified: tests on synthetic reports.
- Open: not run on a connected wheel. Pedal direction and which control moves which field
  still need an owner session (EV-075). No evidence rows added.
