# Checkpoint — 2026-12-30 — panel input pipeline (T2, in progress)

**Session:** 2026-12-30 (P1 — firmware architecture)
**Operator:** owner instruction ("just do it yourself"); work performed by Hermes agent.

## Verified this pass

- **Multi-MCU base confirmed structurally:** each base-file part is flashed to its
  own MCU (tags 0xc0/0xa0/0xb0/0x80 address different flash targets); part 3's MCU
  has its own USB peripheral (19 literal refs — unused in the normal flow or
  boot-only), GPIOB-heavy inputs, TIM4 scan timer and its own UART.
- **Panel input pipeline (part 3, lab base 0x08010000):**
  - `FUN_0801058e` configures 13 GPIOB pins (PB3, PB4, PB5, PB6, PB7, PB8, PB10,
    PB12, PB13, PB14, PB15 — PB14 configured input-floating, the rest input with
    pull) via `FUN_0801136c`.
  - `FUN_0801098c` samples them into 13 state slots (DAT_08010d60..d90): twelve
    inverted (active-low switches) and PB14 non-inverted; then calls the debounce
    and transmit chain (`FUN_08010722`, `FUN_080104d4`).
  - `FUN_08010722` accumulates two rotary dials: TIM2 counter in hardware
    quadrature-encoder mode with a ±9600-count wrap window, and a software
    256-count encoder with a ±256 wrap window.
  - `FUN_080104d4` packs ten button-state bytes into bit fields at frame bytes
    2–3, appends the dial accumulators, computes a 2-byte checksum over the first
    8 bytes (`FUN_080104b8`), stores it at bytes 8–9, and transmits a 10-byte
    frame (`FUN_08013cc4`) — the panel→main-MCU link frame.
- Combined with EV-079–082 (owner button session) the chain is:
  panel GPIO → part-3 frame → main ARM (part 4) → USB report 0x01 bits.

## Inferred / open

- Which GPIO pin is which physical button (T1 vs B1 vs …): the frame packer reads
  debounce copies (DAT_080108d4..fc) rather than the raw sample slots, so one
  indirection remains; the owner session confirms the report-bit side but not the
  pin side. A pin→button table needs that trace or a live capture.
- The exact UART (UART4 vs USART1) and baud rate; erase/finish wire bytes.
- `67 64` device-side handler; device-side authentication (EV-104).

## Owner firmware-request hooks

- SELECT latch / D-pad display switch: the D-pad reaches the PC from the rim, and
  display page switching lives in part 4 (display text builder EV-065 + main loop
  EV-070) — the latch would be new part-4 code plus a rim-input rule.
- Power button: panel-side scan exists (part of the 13 inputs), but the stock
  firmware cannot remap it (EV-084/085) — remapping is part-3/part-4 custom code.

## Next

- Trace the debounce-copy indirection for the pin→button table, or attribute the
  `67 64` handler; both offline.

## Follow-up (same session): pin-to-frame-bit table verified (EV-107, EV-108)

- The frame packer's ten button variables are **the same RAM bytes** as ten of
  the sample slots (pool targets match: 0x2000007c..0x20000085) — no copy
  stage. Exact pin→frame-bit table (part-3 panel frame):
  frame[2] bit0 = PB14 (active-high), bit1..4 = PB4/PB5/PB6/PB7 (active-low),
  bit5 = PB13, bit6 = PB8, bit7 = PA15; frame[3] bit0 = PB3 (active-low),
  bit7 = a var the sampler never writes (set externally).
- Three sampled inputs are unpacked into the 10-byte frame: PA10, PB15 and
  PB12 (state bytes 0x86/0x87/0x88) — candidates for the three D-dials or
  power/K-Drive.
- The dispatcher switches on message-type byte 1 (0x81 read; 0x41/0xfd write)
  with message IDs in byte 2 (6, 9, 10, 0x23, 0x24, 0x26, 0x30, 0xa0, 0xb0,
  0xf0 observed). Value 100 (`67 64`) has no case — its handler is elsewhere
  (boot-mode entry point still unidentified).
- The dispatcher writes DGUS display variables directly via FUN_08012568
  (observed VP pair 0x32/0x33): Tuner commands drive display VPs, confirming
  the wheelbase is the display's variable source.
- Corrects EV-105's "13 GPIOB pins": the sampler reads 11 GPIOB pins, PA15 and
  PA10 (12 reads, one pin re-read), across GPIOB and GPIOA.

## Open

- Frame-bit → button-name table: needs the byte-2/3 bit order correlated with
  the owner's button names (one press-at-a-time live session) — statically the
  pack order is bit0..bit9 but which bit is T1 is not provable offline.
- `67 64` device handler; erase/finish wire bytes.

## Follow-up 2: the 67 64 boot-mode handler identified (EV-109)

- `FUN_080212b8` receives EP2 and, gated on the unlock flag
  (`*DAT_08021524 == 1`, set by the preceding `0x23`-family unlock packet —
  matching the Tuner's unlock-then-SwitchBootMode sequence 0x060009ca(1) →
  0x9e2) and payload `67 64` at buffer offsets 4–5, runs:
  state = 3 → three flash-handshake rounds (FUN_08024b32/08024bf4) →
  state = 0x14 → a 120-byte snapshot (FUN_0801f85a, 0x78) → FUN_08024de2 →
  a page-erase loop at 0x800 (2 KB) stride → FUN_0801e678 = **AIRCR system
  reset** (verified: writes 0xE000ED0C via pool 0x801ea6c).
- The AIRCR reset wrapper family: FUN_08024c68 writes AIRCR with a reason code
  (callers FUN_080106d4, FUN_08020e94); FUN_080106d4 is the early-boot updater
  state machine that consumes the boot request at reset.
- The neighbouring FUN_0802135c parses a 64-byte packet buffer — the boot-mode
  block receiver lives in the same early-code region.
- The skipped base-file range [0x42000,0x48000) is 95.6% nonzero code with a
  vector table (SP 0x20006458, reset 0x08010305) and IWDG/RCC/USART1 pools —
  a distinct pedals-family variant embedded in the base file, not flashed by
  the updater (EV-097) and byte-different from every archived image.

## Closed / still open

- CLOSED: 67 64 device handler (was "unidentified"). Post-reset boot-mode
  enumeration details (PID 7078 descriptors are absent from the app slice and
  likely patched at runtime — the 120-byte snapshot) remain open.
- OPEN: frame-bit→button-name table (needs one live press-at-a-time session);
  erase/finish wire bytes; device-side authentication (EV-104).

## Follow-up 3: boot-mode wire protocol byte-exact; simulator byte-accurate (EV-110)

Owner goal: "work on it until it is ready to test." Done offline:

- Tuner IL re-read with full operand detail resolves the boot-mode wire format:
  - SwitchBootMode `0x060009e2` = local IsUpdating flag + raw 2-byte `67 64`.
  - WriteErase `0x060009e5` = raw 3-byte `01 <tag> 00` (corrects EV-093's
    "00 01 01 <tag>" reading).
  - WriteComplete `0x060009e7` = same `01 <tag> 00` — byte-identical to erase;
    the device tells them apart by its own state (a close packet over a complete
    block set commits; over a partial set it re-erases — the partial-close
    behaviour is a documented model decision).
  - WriteFirmware `0x060009e6` = raw `01 <tag> 38 <offset LE16> <data>` with
    offset = (56*index) & 0xFFFF — the field wraps (part 1 has 3219 blocks), so
    the device must track blocks by its own counter.
  - The "unlock" (0x060009ca) is set_IsUpdating — a local flag, not a wire
    packet; the device-side gate (EV-109) must be armed by other means.
- `updater_sim` rebuilt around a packet parser (`BootDevice.feed`) using these
  exact bytes, with the EV-109 unlock gate on `67 64`; the fault matrix
  (interrupt/resume, missing-block-by-offset-counter, corrupt-verify,
  disconnect/resume, wrong variant, erase-before-write, byte-identity of
  erase/finish) passes against the parsed stream.

## Ready to test

The simulator now implements the decoded protocol byte-for-byte and is the
reference for an owner-run bench test: boot-mode entry, per-part erase →
56-byte blocks → finish, with the expected device states 3 → 0x14 (EV-109).
Hardware testing stays owner-run per docs/safety.md (never on the only unit).

## Follow-up 4: what arms the update gate (EV-111)

- The flag byte the `67 64` handler checks (`0x20000218`, `*DAT_08021524`) is
  NOT armed by a wire packet: the main loop (FUN_080106d4) sets it at STARTUP
  from a persistent marker (`0x2000c631`, pool DAT_080109a4+1): marker == 1 →
  flag = 1 (accept `67 64`), else flag = 2. So `67 64` is only honoured in a
  boot session that came up with the marker already set (and the marker
  survives the reset).
- The marker writer is FUN_0801479e: with `pcVar4[0x2e] != 0` and the sign bit
  of `*(DAT_08014bcc + 4)` set, after a counter passes 3000 it runs the SAME
  core sequence as FUN_080212b8 — FUN_08024de2, page-erase helper
  FUN_08024e56, marker = 1, a 0xff byte, the 120-byte copy FUN_0801f85a,
  FUN_08014e94.
- INFERRED: FUN_0801479e's trigger is a host-independent candidate for the
  "power-on entry into boot mode" unknown (a held condition for ~3000 ticks).
  What drives `pcVar4[0x2e]` and the sign-bit flag is not yet identified.

## Open after this pass

- FUN_0801479e trigger source: who drives `pcVar4[0x2e]` and the sign-bit flag
  (power-on entry candidate); frame-bit→button-name table (live-gated);
  device-side authentication (EV-104); reply semantics (wire-gated).

## Follow-up 5: T2 close-out (EV-116, EV-117)

### Part 3 transmit path corrected (EV-116)

- FUN_08013cc4 is a queue push (length byte + payload into a 0x401-stride ring),
  not a UART call. FUN_08013cf8 drains the ring by calling FUN_08013b48, which
  copies to a TX buffer and starts USART2 TX through DMA1 channel 7 (pool
  0x08013d48 → 0x40004404, the USART2 data register). The 10-byte panel frame
  therefore leaves part 3 on USART2.
- Frame layout verified: bytes 2–3 = the ten button bits; bytes 4–6 = signed
  8-bit dial deltas from FUN_08010722 (TIM2 quadrature with a ±9600 wrap window,
  a software 256-count encoder, and a second timer channel), emitted only when
  the dial moves more than 3 counts every 10 samples; bytes 8–9 = the 16-bit
  byte-sum of bytes 0–7 (FUN_080104b8).

### Report side (EV-117)

- FUN_08016c64 is the report 0x01 builder. It fills report[0x12] bits 4–7 and
  report[0x13] bits 0–3 from one source byte (bits 0–3 → T1–T4, bits 4–7 → T5,
  B1, B2, B3) and report[0x13] bit 4 from a second byte's bit 0 (B4). The
  sources are the OR of a byte at 0x2000a46c (payload byte 8 of the 0x125
  30-byte message stored by FUN_0801ae76) and a struct byte at 0x2000a2cf.
- The 0x124/0x125 message family was traced to the USART1 cluster
  (FUN_0801aba8/FUN_0801ae76).

### Verified vs inferred — T2 close-out

- VERIFIED (static): part-3 pipeline pin→frame bit; the USART2 TX path; the
  frame layout and checksum; the report builder's T/B bit packing; the RMD/
  display side is VP-driven (the dispatcher writes DGUS VPs via FUN_08012568).
- INFERRED / OPEN: the join between part 3's USART2 frame bits and the byte the
  report builder reads (the 0x125 carrier is not built by part 3 in the code
  inspected, and the ARM USART2 callback seen at 0x080109d8 does not parse a
  10-byte frame). Which device speaks 0x124/0x125 on USART1 is also open.
  The frame-bit→button-NAME table therefore stays: pin known, report bit known
  for T1–T4/T5/B1–B4 (148–156), pin↔name join open.

T2 status: DONE for the deliverables named in the queue (named functions and
evidence rows with verified/inferred marks); the pin↔name join is recorded as
an open item, not claimed as verified.
