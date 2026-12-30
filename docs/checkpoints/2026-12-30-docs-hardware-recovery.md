# Checkpoint — 2026-12-30 — Race hardware and recovery research

**Session:** 2026-12-30 (owner request: chip research + flasher/brick recovery)
**Operator:** owner; work performed by Hermes agent.

## Implemented

- docs/hardware-recovery.md: board and chip inventory from the FCC filing
  XGB-231028WH internal photos (base main PCB, display module, pogo PCB,
  touch sub-board, controller board) and the chip families from the binaries;
  recovery routes ranked by evidence (stock boot mode first, then SWD,
  USART bootloader, WCH ISP/WCH-Link, RP2040 BOOTSEL/UF2); implications for
  the spare-wheel question.

## Verified

- FCC photos are real Race internals; board legends read: XONE-TRSS001-Main-AY-4,
  HB-13000-U182-AY, pogo 2201-2-2024, 146666G_Y2065; controller board exposes
  BOOT/DIO/CK/RX/TX pads and a 3.3V/D+/D-/GND header (flashable pads).
- Binary-derived chip families stand: CH58x radio, CH32V20x rim, STM32F1-class
  main/motor/panel MCUs.

## Remains unknown

- Exact MCU part numbers (laser markings below photo resolution); whether the
  main board exposes SWD pads; whether the controller board chip is RP2040;
  recovery tool sequences on real hardware.

## Blocked

- Hardware verification only — spare unit or the owner's unit opened.

## Next

- Owner decides: use a second unit (or open the base) to locate the main
  board's SWD/debug points and take a full readback backup; keep the stock
  boot-mode path as the primary recovery.
