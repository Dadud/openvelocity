# Related work and the Linux ecosystem (2026-12-30)

Public projects that touch the VelocityOne Race, and what OpenVelocity takes
from them. Fact sources are public pages, cited inline; protocol-level claims
about the wheel remain ours (EV-101, EV-102) unless a project states otherwise.

## Kernel force feedback (hid-universal-pidff)

- The Race (`10f5:7077`) is supported by `hid-universal-pidff`, merged for
  Linux 7.3 and backported to 6.12.24+/6.13.12+/6.14.3+ (Phoronix, 2026-10-03;
  LKML pidff series, 2026-09-23). Community status tables rate it "Platinum"
  for FFB (pitwall wheel-support table).
- Reported version sensitivity: on `bcdDevice` 1.78 the pidff driver bound but
  reported zero effect types/slots (linux-steering-wheels issue #24); the same
  setup works on newer firmware. Our own units read base 1.92 (EV-073). This
  independently supports the allowlist rule that writes are version-gated.
- `bcdDevice` is the base firmware version × 100: 0x0192 = 1.92 (EV-073).

## Linux desktop app: SimRig

- [SimRig](https://github.com/Adiakys/SimRig) (GPL-3.0) is a desktop app that
  lists the Race for live inputs, force feedback, strength and centering
  spring, through the kernel pidff driver. Its own text says rotation and the
  rest "stay in their own software".
- It does **not** implement Turtle Beach's profile/settings/display protocol
  (the `67 41 e0` writes, button mappings, profile pages or the report-`0x24`
  display bridge). That surface is OpenVelocity's decoded territory
  (EV-101/102) and remains unaddressed anywhere public.

## Multi-Shift drivers (different SKU)

- `mtorromeo/hid-velocityone-multi-shift` (userspace, GPL-2.0+) and
  `hid-tbvoms` (native kernel module) drive the standalone VelocityOne
  Multi-Shift shifter's input reports. Input-side only; no settings protocol.
  Useful as independent prior art if we ever document Multi-Shift.

## Consequences for OpenVelocity

1. Linux force feedback needs no work from us: the kernel pidff path covers
   it. Our Linux value is the profile/display/config protocol that no public
   project touches.
2. Firmware-version gating is not paranoia: public reports show behavior
   changing across `bcdDevice` values.
3. The settings-write confirmation experiment (read-only monitor during one
   stock-Tuner settings change) stays the plan; no public source replaces it.
