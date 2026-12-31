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

## Chip-ecosystem projects to learn from (2026-12-30)

Researched for the chip families on the Race's boards (EV-112/113). Each entry
offers a concrete tool or reference for a chip we need to build or recover on.

### WCH CH58x BLE (base part 1, tag 0xc0)

- **[cnlohr/ch32fun](https://github.com/cnlohr/ch32fun)** — minimal open-source
  C stack + `minichlink` flasher for WCH RISC-V chips; CH5xx BLE family (incl.
  CH58x: CH581-585) support documented. Gives us a tiny toolchain and a
  USB-ISP flash path without the vendor IDE. (Issue #700 tracks CH5xx/minichlink
  flashing quirks — read before relying on it for recovery.)
- **[CH582Duino](https://mgndler2.github.io/CH582Duino/)** — Arduino core for
  CH582 with USB CDC + IAP/ISP flow notes (Zadig/libusbK binding for ISP mode);
  a working model for "app + bootloader via USB" on this family.
- **[CompoundDev CH582 HID gist](https://gist.github.com/nickfox-taterli/a9c076998a7c2d8fc161c5120e54e6a4)**
  — CH58x composite USB HID keyboard+mouse example (the radio shares the base's
  USB composite descriptors family; HID-on-CH58x references).
- **[ch32-rs/wchisp](https://github.com/ch32-rs/wchisp)** — Rust CLI version of
  WCHISPTool (USB-ISP flash, `wchisp info` chip ID); issue #104 covers a
  CH32V203 unprotect quirk we should know for the rim.

### WCH CH32V20x (rim)

- **[mtkos/ch32v203-minimal](https://github.com/mtkos/ch32v203-minimal)**,
  **[xorbit/CH32V203-makefile-example](https://github.com/xorbit/CH32V203-makefile-example)**
  — bare-metal CH32V203 build examples.
- **[lennox-13/USB-Mass-Storage-UDISK-fw-for-CH32V203](https://github.com/lennox-13/USB-Mass-Storage-UDISK-fw-for-CH32V203)**
  — minimal USB mass-storage firmware on CH32V203 (USB device code for the rim
  family; the "drag to flash" style device model).
- **[cheyao/comu](https://github.com/cheyao/comu)** — tiny bare-metal RISC-V
  USB board; trimming patterns for small builds.

### STM32F1-class MCUs (parts 2/3/4)

- Standard open paths: libopencm3 / STM32duino / PlatformIO, `stlink` +
  OpenOCD, `stm32flash` over USART1 bootloader. A Raspberry Pi Pico running
  **debugprobe** firmware is a cheap CMSIS-DAP adapter for SWD backup/recovery.
- Clone caution: a GD32F103 pin-compatible part can't be ruled out from the
  binary; keep STM32F1 code within the shared register set and verify flash
  timing before trusting timing-dependent code.

### Force feedback and USB HID (protocol/architecture to learn from)

- **[Ultrawipf/OpenFFBoard](https://github.com/Ultrawipf/OpenFFBoard)** —
  open-source force-feedback firmware/hardware: HID PID descriptor layout,
  effect handling and motor-control architecture. Different MCU (STM32F4), but
  the direct reference for our FFB and HID work.

What we took from reading it and other wheel projects (EV-175), written as our own code:

| Practice | Seen in | Here |
|---|---|---|
| Fade force in after start, wake-up or a stop | OpenFFBoard | Done; every increase is gradual |
| Drop all effects when USB sleeps or goes away | OpenFFBoard | Already done |
| End stop doesn't depend on the game's strength | OpenFFBoard's effect ratio | Already done |
| A way to cut force right away | OpenFFBoard's stop input | Hold POWER; software only. A hardware cutoff is still required for motor work |
| Duration 0 means endless | OpenFFBoard; Linux drivers also fixed endless effects | Done |
| Ignore bad effect numbers, limit bad values | OpenFFBoard, Linux drivers | Already done |
| Resend an unchanged report when the computer asks | USB HID's idle rate; OpenFFBoard has a timer | Done, at the computer's rate |
| Settings saved on the wheel | OpenFFBoard, [Arduino-FFB-wheel](https://github.com/ranenbg/Arduino-FFB-wheel) | Done, safe against power loss |
| Limits on speed and torque change, tunable filters, smoothing between updates | OpenFFBoard | Planned for [motor firmware](open-firmware-plan.md#motor-controller) |
| Own USB number | [pid.codes](https://pid.codes) for open hardware | Needed before any release ([options](decisions/0009-recognising-our-firmware.md#the-usb-number)) |

### DWIN DGUS II display (report-`0x24` bridge, show-file tooling)

- **[edward1987/opendgus](https://github.com/edward1987/opendgus)** —
  open-source DGUS II (T5L) designer: visual editor, emulator, UART upload;
  an independent implementation of show-file authoring we can compare our
  `dashboard.py` encoders against.
- **[ginge/libdgus_ii](https://github.com/ginge/libdgus_ii)** — C library for
  DGUS II serial displays; useful protocol cross-check for the `5a a5` frames
  the wheelbase forwards (EV-102).

## Licences and attribution (how we use what we learn)

This repo is MIT (see LICENSE). Learning from a project does not copy its
licence, but copying any of its code does — so the rules are:

- **Cite in docs.** Every project we learn from is credited here with author,
  URL and licence. Protocol or behaviour facts are written in our own words
  from our own evidence; the source is a pointer, not a paste.
- **Code we may reuse:** MIT, BSD-2/3-Clause, Apache-2.0, ISC — permitted with
  the original copyright notice kept (LICENSE/NOTICE or in-file header) and a
  CREDITS line. BSD/MIT require preserving the copyright notice and licence
  text for copied parts.
- **GPL/LGPL projects:** used as **tools or references only**, never copied
  or linked into this MIT codebase. Running a GPL tool (e.g. wchisp,
  opendgus, SimRig) is fine; ideas learned from reading them are
  re-implemented independently. If we ever want to derive code from a
  copyleft project, that is a separate licensing decision (it would bind the
  combined work).
- **Tools used but not redistributed** (ST-Link tools, OpenOCD, WCHISPTool,
  minichlink, picoprobe) are credited in docs/hardware-recovery.md when
  referenced; no binaries are vendored.
- **Unknown or unverified licences** are flagged; nothing is copied from them
  until checked.

| Project | Licence (SPDX, GitHub API 2026-12-30) | How we use it |
|---|---|---|
| cnlohr/ch32fun + minichlink | MIT | reference / tool for CH58x + WCH build/flash |
| ch32-rs/wchisp | GPL-2.0 | tool (run, never copy/link) |
| mgndler2/CH582Duino | LGPL-2.1 | reference only |
| mtkos/ch32v203-minimal | MIT | reference |
| xorbit/CH32V203-makefile-example | BSD-2-Clause | reference (keep notice if copied) |
| cheyao/comu | no licence detected | reference only; nothing copied |
| Ultrawipf/OpenFFBoard | MIT | reference for HID PID/FFB architecture |
| ranenbg/Arduino-FFB-wheel | none stated | readme only; nothing copied |
| JacKeTUs/universal-pidff | GPL-2.0 | readme only; nothing copied |
| edward1987/opendgus | GPL-3.0 | tool / protocol cross-check; never copied |
| ginge/libdgus_ii | MIT | reference; keep notice if copied |
| Adiakys/SimRig | GPL-3.0 | tool / reference only |
| mtorromeo/hid-velocityone-multi-shift | GPL-2.0 | reference only |
| systemik/keychain-wave | MIT | reference |
| lennox-13/USB-Mass-Storage-UDISK-fw-for-CH32V203 | not resolvable via API (404 on 2026-12-30) | reference only until checked |
| MisterK-QwQ/FreeRtos-Ch32v203 | not resolvable via API (404 on 2026-12-30) | reference only until checked |
| mtorromeo/hid-tbvoms | not resolvable via API (404 on 2026-12-30) | reference only until checked |

## Ferrite: firmware from scratch for another closed device

- [Ferrite](https://github.com/FerriteFW/ferrite) (PolyForm Noncommercial) replaces the firmware of a two-way radio.
  Nothing in it is about wheels. We took its methods, not its code: [how we work](methods.md).
