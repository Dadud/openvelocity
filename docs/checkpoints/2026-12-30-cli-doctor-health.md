# CLI checkpoint — wheel health checks in `doctor`

Date: 2026-12-30 · Branch: `cli/doctor-health` · Author: Claude (AI agent, for the owner)

- Added: `doctor` checks the wheel's USB mode, whether its input reports can be read, and
  whether the two base version sources agree. It never reads a wheel in boot mode.
- Changed: a missing firmware archive is skipped unless one was configured, so people
  without an archive can pass. A missing wheel now fails the check. `checks` in the JSON is
  a list of `name`, `status` and `detail`.
- Verified: tests on a fake wheel.
- Open: not run on a connected wheel. No evidence rows added.
