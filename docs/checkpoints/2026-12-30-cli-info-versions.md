# CLI checkpoint — installed versions in `info`

Date: 2026-12-30 · Branch: `cli/info-versions` · Author: Claude (AI agent, for the owner)

- Added: `info` reports the base version from the USB release number, and display, pedals
  and shifter versions from the wheel's own heartbeat (up to 4 seconds of listening).
- Changed: `info` prints text unless `--json` is given. The JSON drops
  `expected_components` and adds `versions`, `state` and `problem`.
- Verified: tests on a fake wheel.
- Open: not run on a connected wheel. Pedals and shifter versions are inferred (EV-074),
  and are marked so in the output. No evidence rows added.
