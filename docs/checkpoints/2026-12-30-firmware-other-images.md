# Checkpoint — 2026-12-30 — W4 other images

Workstream W4 of docs/research-plan.md. One note per image under docs/firmware/.

## Implemented

- docs/firmware/{part2-motor, part1-radio, rim, pedals, shifter}.md; EV-126.

## Verified (reference-level)

- Peripheral inventories with owning functions for part 2 (motor timers RCC),
  pedals (ADC1/ADC2 sampling owners), shifter (TIM3/4/5 owners), rim
  (TIM2/3/4 + ADC1 literals), part 1 (only six 0x4000 literals — thin).

## Open

- All semantics (FFB translation, pad calibration, shift gate logic, rim ADC
  channel map, radio service) and every cross-MCU link for these images.
