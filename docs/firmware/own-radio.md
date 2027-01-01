# Our radio program

Source: [`openfw/radio/`](../../openfw/radio/main.c), 4.8 KB, with the radio driver in [`openfw/air/`](../../openfw/air/air.c) that [our rim program](own-rim.md) uses too. **It has never run on a chip.** What stock's does is in [part 1](part1-radio.md).

```sh
python openfw/build.py generated/openfw            # needs riscv64-unknown-elf-gcc for this part
python -m openvelocity.vwheel generated/openfw own-radio own-radio-rim own-radio-compare --stock FILE --rim RIMFILE
```

## What is shown, in simulation

- **The same as stock** for 33 messages, good and bad, on all four ports and to the rim. Silent parts are forgotten at the same message (EV-359).
- **With the rim's own program** on the other end, all 19 controls reach the computer and no packet goes unanswered (EV-360).
- Noise on every port doesn't stop it, and a main loop that stops restarts the chip after 0.42 s. Stock's program sets up no such watchdog that we saw.

## Different from stock

| What | Ours | Why |
|---|---|---|
| Port 3 | Hears every message | Stock never starts over there, so it understands the first message and then one in several (EV-361) |
| A rim packet with a wrong sum | Ignored | Stock passes it on for the standard rim |
| Rim bytes past its 16 | Zeros | Stock sends what lay in its buffer. Nobody reads them |
| Transmit power | 0 dBm | Stock's isn't known. Never raise it without a reason |
| Bluetooth for the phone app | **None** | Needs a whole Bluetooth program. The app on the phone won't find the wheel |
| Pairing another rim | **Not yet** | The paired rim's number stays in the chip and is used. We never write there |
| Updates for accessories | **Not passed on** | A failed one could cost the accessory |
| F1-style rim | Received, its lights aren't sent in full | After the standard one |

## What no simulation can settle

The simulated radio registers and our driver rest on the same public source, so they can't check each other (A-55).

- Whether the chip answers a packet by itself in this mode, and in time for the rim. The public source names the switch; nobody shows it at work.
- Whether its tuning works on this chip. Theirs is tried on similar ones; we left one fine step out, as they advise.
- The check result of a packet isn't known for this chip. We use the sum inside the rim's message instead.
- Whether the base's loader can replace a radio program that doesn't work. Stock's radio program holds nothing that helps an update (EV-250 to
  EV-255), so the loader most likely gets there without it. **Inferred.**

A development board with this chip (CH582 or CH583) and one with the rim's (CH32V208) could settle the first three without touching the wheel.
