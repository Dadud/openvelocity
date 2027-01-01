# Our pedals program

Source: [`openfw/pedals/`](../../openfw/pedals/main.c), 10.9 KB, of which 6 KB are the two curves and the brake's as tables that `build.py` works out. The USB part,
[`openfw/plug/`](../../openfw/plug/usb.c), is shared with [our rim program](own-rim.md). **It has never run on a chip.** What stock's does is on the
[pedals page](pedals.md).

```sh
python openfw/build.py generated/openfw
python -m openvelocity.vwheel generated/openfw own-pedals                    # needs nothing private
python -m openvelocity.vwheel generated/openfw own-pedals-compare own-pedals-install own-pedals-back --pedals PEDALSFILE
```

## What is shown, in simulation

- **The same as stock** in 59 comparisons: 26 positions of the three pedals, four of its settings, its version, a damaged message, what it saves and the mark it leaves for
  the loader. The base and a computer get the same numbers from both (EV-367).
- **With our radio, panel and main programs** each pedal reaches the computer by itself.
- **Stock's own pedals loader takes it**, also after a power cut during the update, and starts it. Asked over USB, our program hands over to that loader,
  which puts stock's program back whole (EV-368). This is the maker's loader itself running on our chip model, not a stand-in.
- **From the app:** the tool that real pedals would get does the same, with the maker's loader, also after a power cut, a stopped app and a lost answer (EV-382):
  `python -m openvelocity.vwheel.pedals_install generated/openfw --pedals PEDALSFILE`.
- **On trial:** a new program that no computer sets up within a minute, or that crashes before that, goes back to the loader by itself (EV-383). Without it, a mistake like
  our first main program's (EV-347) would leave pedals that nobody can reach.
- A program with one wrong bit asks for the loader by itself, and a main loop that stops restarts the chip.
- `openfw/check.py` proves from the compiled code that nothing writes below `0x0800a000`, where the loader is.

## Different from stock

| What | Ours | Why |
|---|---|---|
| First start | On trial until a computer has set it up once. Noted in flash at `0x0802f800`, which every update empties | The only way to ask for the loader is over USB, or from the base |
| The loader | Never written | Stock erases and rewrites it at the first start after every update (EV-369). A power cut then leaves dead pedals |
| First message | About 0.1 s after power-on | Stock waits 1.8 s for its USB part first. Ours reads the released pedals at once |
| Settings with a large sum | Taken | Stock adds up the two bytes of the sum instead of joining them, so it drops messages whose sum is 256 or more |
| A new curve | At once | Stock uses the old one until it has saved, half a second later |
| Reading settings back | Right | Stock repeats two of the six |
| Dead zone | At most 90% | More leaves no way for the pedal to go |
| Converter | 12 MHz | Stock runs it at 27 MHz, twice what ST's manual allows |
| USB report, name and number | Our own, 8 bytes, 1209:0003 for testing only | We don't pass for the maker's |

## What no simulation can settle

- What the sensors really give, and whether a slower converter reads them as steadily.
- Whether the real pedals take an update the way their loader does in simulation. The way in exists: they have a USB plug and work on a computer by themselves (EV-370).
- Which chip it is. The program uses only what an STM32F103 has, at 72 MHz.
