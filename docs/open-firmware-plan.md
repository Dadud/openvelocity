# Plan: open firmware for the whole wheel

What replacing each stock program would take, in the order we'd do it ([decision 0006](decisions/0006-open-firmware-from-scratch.md)).
Source lives in [`openfw/`](../openfw/README.md).

| Order | Chip | What it does | What our own version would bring | State |
|---|---|---|---|---|
| 1 | Control panel | Buttons, dials, lights | Clean button presses, lights we control, proof that the whole route works | **Written; passes against stock in simulation** |
| 2 | Main | USB, menus, profiles, link to everything else | SELECT latch, bindable controls, open settings | **Controls, force feedback, end stops, menus and settings written; work in simulation** |
| 3 | Motor controller | Turns the motor **and computes every force effect** | Finer position, smoother damping, tunable filters | [Written](firmware/own-motor.md), simulation only |
| 4 | Radio, rim and pedals | Wireless link to the rim; pedal readings | A wheel that runs our code only | [Radio](firmware/own-radio.md), [rim](firmware/own-rim.md) and [pedals](firmware/own-pedals.md) written, in simulation |

## What stands in the way

- **Main chip and Xbox.** Consoles only accept devices that pass Microsoft's authentication. We
  won't bypass that, so an open main program should be expected to work on PC only. Going back
  to stock restores Xbox. This is the biggest trade-off of a fully open wheel.
- **Radio and rim.** The chip maker's radio library is closed. The link to the rim doesn't need it: a public driver
  covers that mode ([our radio program](firmware/own-radio.md)). Bluetooth for the phone app would need more.
- **The display** runs its maker's own system. We can author its pages, not replace its kernel.
- **Recovery.** The loaders are never replaced. Each program of ours must keep the command that
  returns to them, and there is no spare wheel to prove it on ([decision 0010](decisions/0010-no-spare-wheel.md)).

## Motor controller

The stock program runs effects such as constant force, ramps, periodic waves, spring, damper
and friction, up to 14 at once, then filters the sum and drives the motor (EV-158, EV-159).
Improvements worth designing for:

1. **Finer wheel position.** Stock keeps 14 bits per turn (0.022 degrees). The sensor's read
   command matches a 21-bit part, so stock may be discarding detail (inferred, EV-159).
2. **Better speed estimate.** Stock takes one speed value per 15 position readings and smooths it.
   Damping and friction depend on speed, so a better estimate should feel smoother.
3. **Filters you can tune**, with the stock behavior as the default.
4. **Limits in the torque loop**, as OpenFFBoard has: how fast torque may change, and less torque
   when the wheel spins too fast. Both act on every step of the motor loop, so they can't live in
   the main chip.
5. **Smooth steps between game updates.** Games send force far less often than the motor loop runs.

What it needs before any code runs on a motor: current-sensor scaling, motor constants, the
meaning of the fault inputs, and the safety gate: independent power cutoff, emergency stop,
watchdog, sensor-fault handling and temperature limits, checked by someone qualified. Until
then it runs against a simulated motor only.

## Next steps

1. Motor: a simulated motor, and the effect calculations compared with stock on the same inputs.
2. On a spare wheel: prove recovery, then try the panel program first.
