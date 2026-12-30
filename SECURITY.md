# Security and safety reports

OpenVelocity talks to a wheel base with a high-torque motor. Report these privately rather
than in a public issue:

- code, a pull request or a release that could send data to the device, flash firmware,
  or change protection, torque or calibration (the project is read-only, see
  [safety](docs/safety.md))
- vendor binaries, decompiled vendor source, device serials or raw captures that were
  committed or attached somewhere public
- anything that bypasses authentication or signature checks

How: use **Report a vulnerability** on the repository's Security tab. If you don't see it,
open an issue that says only that you have a safety report, with no details, and the owner
will contact you.

If you think a change has already made a wheel unsafe, unplug the wheel base first.
