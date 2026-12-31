# 2026-12-30: firmware, our own panel program and the open firmware plan

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Findings

- EV-156: full hardware and message description of the panel chip.
- EV-157: our panel program sends the same reports as stock in simulation.
- EV-158: the motor chip is not an STM32F1; likely a Nations N32G455.
- EV-159: the motor chip computes the force effects.

## Changed

- Decision 0006: firmware from scratch, every chip in scope for design, safety rules unchanged.
- New `openfw/` with the panel program and build script. CI builds it on Linux.
- `thumb_sim` can model peripheral registers.

## Verified

- 276 tests pass, 18 of them for the panel program.

## Open

- Real clock behavior after the loader hands over: the loader may leave the chip's undocumented
  clock registers set. Check on spare hardware before trusting the baud rate.
- Motor facts listed in `docs/firmware/part2-motor.md`.
