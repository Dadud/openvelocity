# Pedals (W4)

- Linked at 0x08010000 (SP 0x20006460, reset 0x08010305), 64,100 B,
  17,004 B free from 0x08015d94 (EV-121).
- Peripherals: RCC 75, FLASH 37, **ADC1 15**, GPIOA 14, AFIO 5, GPIOB 3,
  **ADC2 2**; USB pool present (2 words) — pedals is its own USB device
  (Tuner PedalsManager, PIDs 7079/7080).
- ADC owners: FUN_080107a8 (13 refs) and FUN_0801074c (2, also ADC2) — the
  load-cell / analog sampling block. GPIOA users: FUN_0801d3ea (8),
  FUN_08013264, FUN_0801d394.
- Open: calibration curves, USB report layout, load-cell conversion math.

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
