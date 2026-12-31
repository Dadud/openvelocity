# Shifter (W4)

- Linked at 0x08010000 (SP 0x200051d0, reset 0x080147d1), 39,428 B, almost no
  free flash.
- Peripherals: RCC 36, FLASH 21, GPIOA 11, GPIOB 11, TIM5 9, TIM3 9, TIM4 8,
  TIM1 8, TIM8 8, TIM6/7 5, AFIO 1, USB pool 1 — its own USB device
  (Tuner ShiftDevice, PIDs 7096/7097).
- Timer owners: TIM5 — FUN_0801169c, FUN_08011854, FUN_08015826; TIM3 —
  FUN_08012ec0 (3), FUN_0801193a; TIM4 — FUN_08011620, FUN_08011830.
- Open: gate-detection logic, USB report layout, pattern config storage.
