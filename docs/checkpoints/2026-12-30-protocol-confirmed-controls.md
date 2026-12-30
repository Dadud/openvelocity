# Protocol checkpoint — controls confirmed on the wheel

Date: 2026-12-30 · Branch: `protocol/confirmed-controls` · Author: Claude (AI agent, for the owner)

- Verified on the owner's wheel, input reads only: `info`, `doctor` and `monitor` run, and
  four recordings cover the controls listed under
  [Confirmed on hardware](../protocol/tuner-report-layouts.md#confirmed-on-hardware).
- Fixed: A, B, X, Y, LSB, RSB, LT, RT, RS1, RS2, E1 and the D-pad each showed up twice in `monitor`
  because the wheel reports them in two places.
- Evidence: EV-079 to EV-082. The recordings stay in the ignored `generated/captures/`.
- Open: shifter and the other controls listed there as not tested; a label-by-label check
  of LSB, RSB, SHARE, B1–B4 and T1–T5; which dial changes game volume (not E2, per the owner).
