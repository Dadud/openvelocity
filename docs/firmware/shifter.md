# Shifter (W4)

- Linked at 0x08010000 (SP 0x200051d0, reset 0x080147d1), 39,428 B, almost no
  free flash.
- Peripherals: RCC 36, FLASH 21, GPIOA 11, GPIOB 11, TIM5 9, TIM3 9, TIM4 8,
  TIM1 8, TIM8 8, TIM6/7 5, AFIO 1, USB pool 1 — its own USB device
  (Tuner ShiftDevice, PIDs 7096/7097).
- Timer owners: TIM5 — FUN_0801169c, FUN_08011854, FUN_08015826; TIM3 —
  FUN_08012ec0 (3), FUN_0801193a; TIM4 — FUN_08011620, FUN_08011830.
- **Sensor** (EV-263): a magnetic position sensor on pins PB12 to PB15, driven by software. Its commands match the Melexis MLX90393
  (inferred). The gears are places the user teaches it, and it then looks which place is nearest.
- **Start** (EV-261): clocks, settings, lights, link to the base at 921,600 baud, 700 ms for USB, then the sensor. It sleeps when unused.
  **Interrupts:** USB (36, 58) and timers (44, 46, 66, 70, 71). **Saved:** gear places and settings at `0x0800f000`.
- Functions: [shifter](functions/shifter.tsv).
- Open: USB report layout.
