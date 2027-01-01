# Our rim program

Source: [`openfw/rim/`](../../openfw/rim/main.c), 7.8 KB, with the radio driver in [`openfw/air/`](../../openfw/air/air.c) that
[our radio program](own-radio.md) uses too. **It has never run on a chip.** What stock's does is on the [rim page](rim.md).

```sh
python openfw/build.py generated/openfw            # needs riscv64-unknown-elf-gcc for this part
python -m openvelocity.vwheel generated/openfw own-rim own-rim-plug                    # needs nothing private
python -m openvelocity.vwheel generated/openfw own-rim-compare --rim RIMFILE
```

## What is shown, in simulation

- **The same as stock** for 61 combinations of buttons, paddles and dials turned to several places, 13 colors, wrong answers, a base that falls silent
  and comes back, and switching off (EV-362).
- **With our radio, panel and main programs**, so without any code of the maker's, all 19 controls, both paddles and a dial reach the computer, and a
  color reaches the lights (EV-363).
- **On a USB cable** (the rim has a [socket](rim.md#usb)) a computer finds it and sees every button. When asked, it leaves the same mark for the loader as stock's, and restarts (EV-364).
- **On trial:** a new build that no computer sets up within a minute, or that crashes before that, asks for the loader by itself (EV-384), as in
  [the pedals](own-pedals.md).
- A damaged answer is ignored, and a main loop that stops restarts the chip after 0.4 s.

## Different from stock

| What | Ours | Why |
|---|---|---|
| Dial turned back across where it was at switch-on | Counted right | Stock's counter and its sum differ by one there, so it loses a count (EV-365) |
| USB report, name and number | Our own, 10 bytes, 1209:0002 for testing only | We don't pass for the maker's |
| Way to the loader | `64 fe 01` over USB, as stock. Also SELECT held for 5 s from power-on with no base answering | In case our USB part doesn't work on the chip |
| Pairing with another base | **Not yet** | Together with the radio's (B-23). The rim needs nothing for the base it has: that one keeps the rim's number |
| Transmit power | 0 dBm | Stock's isn't known |
| F1-style rim | Not covered | A separate device, after this |

## What no simulation can settle

- Everything about the radio named on [our radio's page](own-radio.md#what-no-simulation-can-settle). Here the rim speaks first and the chip has to start listening by itself.
- Whether the rim's loader starts our program, and looks at the mark the way stock's code suggests. **The loader isn't in any file we have**, so the way back to
  stock for the rim is inferred, not shown.
- The lights' timing on the real strip, and which pads the pins go to.
- `0x4002202c`: stock sets bits there before it starts its radio library. No public source we found names that register. We don't touch it.
