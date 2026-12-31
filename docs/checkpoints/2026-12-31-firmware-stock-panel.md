# 2026-12-31: firmware, our main program with the stock panel

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel, and our firmware didn't change.

## Findings

- EV-199: the main chip can see where each toggle switch sits. Stock hides it from the computer.
  [How stock treats them](../firmware/part4-main.md#toggle-switches).
- Our main program works with the stock panel program in simulation, so a first install can leave the
  panel alone.

## Changed

- `tests/test_wheel_together.py`: stock's panel program, the motor chip's own hand-over code and our main
  program in one simulation. Needs the private archive, so it is skipped in CI.

## Verified

- All nine buttons and switches, two dials, binds and screen mode on a switch, and a lost panel, each wired
  and by radio. The stock panel obeys the restart message our program sends.
- Three bugs planted in our main program were each caught.

## Open

- Not simulated: the radio chip, the panel's second dial and its lights, and electrical timing.
- Flicking each switch on a wheel that runs our program.
- Next: how the companion recognises our firmware.
