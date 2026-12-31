# Base part 2 — motor MCU (W4)

- Linked base 0x08006000 (vector table reset 0x080061b1, SP 0x200057b8),
  53,248 bytes, effectively no free flash (EV-121/122).
- Peripherals referenced by pool words + owner functions: RCC 40 refs, FLASH 21,
  AFIO 16, TIM4 11, TIM1 11, GPIOC 7, TIM8 7, GPIOD 5, TIM3 5, GPIOA/B 3,
  TIM5..7 2-3. (Counts are reference counts, not call counts.)
- Timer cluster owners: TIM1 — FUN_0800b478, FUN_0800c2fc, FUN_0800c738,
  FUN_0800c458; TIM8 — FUN_0800c738, FUN_0800c458, FUN_0800c568, FUN_0800c5c8;
  TIM4 — FUN_0800c2fc, FUN_0800c738, FUN_08011368; RCC init cluster
  FUN_0800b704, FUN_0800b668, FUN_0800b680, FUN_0800b698.
- Reading: the two advanced timers (TIM1/TIM8) plus the TIM3/4/5 group and
  AFIO/GPIO pins " TIM8/TIM1 = 3-phase PWM pair or complementary PWM channels "
  is consistent with a motor driver stage; verification of the pin/channel
  mapping and of the ADC/current sensing path is still open.
- Open: FFB command → motor translation, current/limit protection logic, link
  to part 4 (bus not matched yet).
