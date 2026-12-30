# Recovery boundaries and open questions

Purpose: know, before any write experiment, how a half-flashed component gets back to
stock. Nothing below has been tested on hardware; every claim is labeled.

## Vendor-documented stock recovery (untested by us)

- The VelocityOne Tuner app supports **re-installing firmware** (app ≥ 1.1.13 era notes).
  This implies the device remains enumerable in a flash-accepting state after a failed or
  interrupted update. **Confidence: vendor claim only — not verified by us.**
- Consequence: a bricked-but-enumerating component is plausibly recoverable with stock
  images (archived + MD5-verified) through the vendor app. Plausible ≠ demonstrated.

## Unknowns that block real recovery engineering

1. Flash-mode entry: host command over HID vs. dedicated bootloader interface — unknown.
2. Bootloader identity and location: Cortex-M boards show app images based at 0x08010000 /
   0x08014000, implying a resident bootloader in the first sectors — but its code is NOT
   in the CDN images (unknown, EV-pending). WCH CH58x/CH32V20x ship factory ISP bootloaders
   in ROM; entry pins/sequences unverified for these boards.
3. Device-side image authentication (if any): unknown. Host-side MD5 is not evidence.
4. Board-level debug access (SWD pads, ISP UART pins): requires owner hardware inspection
   (non-powered). Not performed yet.

## Rules until then

- Prefer vendor recovery paths for any real test; do not claim recovery because a
  reinstall button exists.
- Any real update experiment happens on separate bench hardware with owner approval —
  never the production wheel (roadmap Gates 4/5).
- Before replacing any component image, determine what state exists on the device but not
  in vendor images (calibration, identity, licensing) and whether a replacement can
  preserve it.
