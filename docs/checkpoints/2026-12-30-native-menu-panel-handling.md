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
