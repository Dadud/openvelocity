# Pedals (W4)

- Linked at 0x08010000 (SP 0x20006460, reset 0x08010305), 64,100 B,
  17,004 B free from 0x08015d94 (EV-121).
- Peripherals: RCC 75, FLASH 37, **ADC1 15**, GPIOA 14, AFIO 5, GPIOB 3,
  **ADC2 2**; USB pool present (2 words) — pedals is its own USB device
  (Tuner PedalsManager, PIDs 7079/7080).
- ADC owners: FUN_080107a8 (13 refs) and FUN_0801074c (2, also ADC2) — the
  load-cell / analog sampling block. GPIOA users: FUN_0801d3ea (8),
  FUN_08013264, FUN_0801d394.
- **Converter** (EV-262, answers U-04): converter 1 with DMA reads PA3, PA4 and PA5, and averages 30 readings. A job every millisecond (EV-267) sends the
  `23 01` message to the base at 921,600 baud and the USB report.
- **It rewrites its own loader** (EV-369, corrects EV-262). The program carries a loader image at `0x0801a000`. At the first start after an update it
  erases and rewrites `0x08000000` to `0x08006000` without looking whether they differ, up to ten tries, then erases the first page of the image so that it
  happens only once. That takes about 1.3 s in simulation. A power cut then would leave pedals that don't start. The base's programs have no such routine.
- **Loader:** starts the program unless its saved mark or pin PB12 held low asks for an update. It erases `0x08010000` to `0x08030000`.
- **Start** (EV-261): clocks, loader check, settings, 2.5 s with USB off, USB, link to the base, watchdog. **Interrupts:** USB
  (36, 58) and a pin (39). **Saved:** settings at `0x0800a000`, the update mark at `0x0800d000`.
- Functions: [pedals](functions/pedals.tsv), [its loader](functions/pedals-loader.tsv).
- [Our own program](own-pedals.md) for them.

## What the numbers go through (EV-367)

Counted in readings of 0 to 4095, whole numbers, rounded down. Throttle is PA5, brake PA4, clutch PA3. All of it is verified in simulation against stock's program.

1. **Noise:** a change of more than 20 is followed, and so is every change in the 0.4 s after it. Otherwise the old reading stays.
2. **Range:** in the first 0.1 s a released pedal gives its lower end, if it reads below 768 (brake: 1280). The upper end starts 2560 above it (brake: 1280 above). Both
   ends then only move outwards. Nothing of this is saved.
3. **Dead zone** `d` in percent: the way starts at `lower + (upper - 100 - lower) * d / 100 + 200` and ends at `upper - 100`.
4. **Two slopes:** the first two thirds of the way give 0 to 341, the last third 341 to 1024.
5. **Curve:** 1 is straight (times 64), 0 is the power 2.5, 2 is the power 0.45, or 0.2 for the brake, all ending at 65535. Stock's default is 1 and no dead zone.

| Message | Bytes |
|---|---|
| to the base, every 4 ms | `23 01 04 01` (version 1.04), throttle, brake, clutch as 16 bits each, 16-bit sum of the first 10 bytes |
| from the base: settings | `23 01 02 02`, dead zone of clutch, brake, throttle, then their curves, sum |
| from the base: update | `23 01 0f 0f`: leaves the mark and restarts |
| to a computer, when something changed | report 1: a button byte, the three pedals as 16 bits each, two zeros |
| from a computer | report `64`: `41 e0` and the six settings; `81 01` asks for the version, `81 e0` for the settings; `fe 01` leaves the mark and restarts |

Settings are saved half a second after the last change, at `0x0800a000`: the word `11ff11ff`, then the six as 16 bits each.

## 0x123 message family in the pedals firmware (EV-143)

- Parser (around FUN at file-offset lines 2977-3000): accepts a buffer whose first
  u16 is 0x123 and whose next u16 is either 0x202 or 0xf0f:
  - 0x202 variant: reads five field bytes (bytes 2,3,5,7,9 and +0xb), checks
    FUN_080139e8(buf,10) against bytes [5]|[0xb], copies fields into state
    0x2000... (DAT_08013244/3248), sets a flag + timestamp.
  - 0xf0f variant: control action (calls FUN_080117a8/08011668/0801173c /
    080116e8 / 080113c8(0x14) then spins — looks like a reset/boot hand-off).
- Builder FUN_08013b30: builds a 12-byte frame at DAT_08013be0 starting with
  u16 0x123; three u16 fields from FUN_08013dac(i, ...) at +2/+4/+6 (or via
  DAT_08013bdc copies); checksum FUN_080139e8(buf,10) written at index 5;
  u16 0x104 stored at +2; then sent with FUN_08012f58(buf,0xc) (12 bytes).
- Reading: the 0x123/0x1123 block family the ARM USART3 parser accepts matches
  the pedals' wire protocol family. Pedals are also a candidate for the
  USART3 composite (or share the protocol with its source); role unproven.
