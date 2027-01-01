# Our motor program

**Simulation only. It must not run on a wheel** until the [safety gate](../safety.md#path-out-of-these-prohibitions-roadmap-gates) is met, and software alone can't meet it.

Source: [`openfw/motor/`](../../openfw/motor/main.c), 8 KB. `current.c` is the fast loop, 18,000 times a second: it measures the currents and sets the voltages.
`force.c` works out the force, once a millisecond. `main.c` does start-up, messages and saved angles. What stock's does is on the [motor page](part2-motor.md).

```sh
python openfw/build.py generated/openfw
python -m openvelocity.vwheel generated/openfw own-motor own-motor-trouble own-wheel     # needs nothing private
python -m openvelocity.vwheel generated/openfw own-motor-compare --stock FILE            # about 7 minutes with pypy3, several times that without
```

## What is shown, in simulation

- **The same force as stock** in 30 of 33 cases, both programs on the same simulated chip, motor and hands: constant forces, ramps, waves, springs, dampers,
  friction, the sliders and the end stop. The other three differ on purpose, see below (EV-371).
- **With our main and panel programs** it finds the center, passes on the panel's buttons and gives the force the stand-in for stock's gives (EV-372).
- **With our programs on all six chips**, nobody else's code, the wheel starts, finds its center, and the rim, pedals, panel and force work (EV-372).
- **In trouble it lets go.** Nine kinds: its own program stopping (the watchdog needs 0.2 s for that one, EV-376), main chip silent, supply at 11.5 V, at 51 V once and ten times, a sensor that jumps or goes silent, 40 A measured, and the chip's
  own comparators cutting the stage off (EV-373).
- The very first start finds where the magnets point, saves it where stock does, and uses it.
- `openfw/check.py` proves from the compiled code that nothing writes below `0x08006000`, where the loader is, that only the two pages of saved angles are erased, and that only
  named functions touch the power stage.

## Different from stock

Ours never gives more force, and each limit is stock's or stricter.

| What | Ours | Stock |
|---|---|---|
| The main chip goes silent | No force after 0.2 s, back over 0.5 s | Keeps the last force for ever (EV-234) |
| A game switches the forces off (`0c 02`) | They stop | Goes on |
| Fading in and out (envelope) | Works for every effect | Left out for constant forces and ramps |
| Start angle of a wave | As the game asked | Read in another unit |
| A smaller range is chosen | The end stop closes in at about 180 degrees a second | It is there at once, at a third of its force for 2 s |
| Supply below 12 V | Off after 11 ms | After about 20 ms |
| Supply above 45 V | Pauses for 0.1 s. Stays off after ten times in quick succession | Sets a flag and goes on |
| Measured current above the limit | 36 A, 10 ms | 38 A, about 1.7 s |
| Finding the center | The shorter way | Always the same way |
| The sensor's own correction (`0x0806f000`) | Not used | Used when it was saved |
| Messages `0a` to `0d` (small loadable programs) | Left out | Runs them |

Stock lets sine waves, and only those, through a filter that takes the fast ones down to a ninth. Ours does the same, fitted to what stock gives.

Ten, because hands that yank the wheel nearly three turns into the end stop already make it happen six times in the model.

## What no simulation can settle

- **Everything about real amps, volts and heat.** The scales are inferred (A-53), the motor's numbers are guesses (A-10), and the model's switches are ideal.
- Whether the comparators trip when they should. The model leaves them quiet, and the run above only shows what the program does once they have (A-52).
- Dead time, noise on the current readings, and what an open stage does to a turning motor.
- **Hands on the rim at the very first start.** It then saves a wrong place for the magnets, and nothing checks it.
- Someone who holds the wheel while it looks for its center. Ours keeps up its small push and never gives up.
- A sensor that freezes looks like a wheel that stands still. Neither program notices.
