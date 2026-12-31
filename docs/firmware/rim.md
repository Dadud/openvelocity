# Rim — CH32V20x (W4)

- RISC-V (CH32V20x, QingKe-xwchc) 51,172 B, `CH32V20x_BLE_LIB_V1.1` string in
  the image; decompiled (qingke/rim).
- Peripheral literals in the pseudocode: 0x40000400 (TIM3) x16, 0x40000800
  (TIM4) x16, 0x40012400 (ADC1) x15, 0x40000000 (TIM2) x14, 0x40012c00 (TIM1)
  x8, 0x40000c00 (TIM5) x6, DMA 0x40020080/0x40020008, GPIOA/B/C.
- Reading: three general-purpose timers (TIM2/3/4) plus ADC1 with ~15 refs is
  consistent with quadrature encoding of the rim controls and analog sampling
  (paddle/clutch axis); verified function names not yet attached.
- Open: rim→base link protocol, ADC channel ↔ control mapping, BLE usage on
  the rim.
