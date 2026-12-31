# Versions compared

Function by function (EV-264, EV-265). The full lists, with our names, are in
[pc-1.92-vs-ps5-0.14.tsv](functions/pc-1.92-vs-ps5-0.14.tsv). *Same* means the same instructions; *numbers* means only constants or
addresses differ; *changed* means over half of the instructions still line up. Leftover code is not counted. A function
whose partner changed too much counts as "only" on both sides, so the last two columns are upper limits.

## PC/Xbox 1.92 against PS5 0.14

The PS5 files are for comparison only and must never go on a PC/Xbox wheel.

| Program | Same | Numbers | Changed | Only PC | Only PS5 |
|---|---|---|---|---|---|
| Main | 388 | 21 | 132 | 174 | 227 |
| Motor | 203 | 8 | 63 | 87 | 146 |
| Panel | all, the program is identical | | | | |
| Radio | 580 | 401 | 18 | 93 | 113 |
| Shifter | 255 | 2 | 12 | 84 | 53 |
| Rim | 179 | 76 | 13 | 90 | 66 |
| Pedals | all, the file is identical | | | | |

What that comes down to:

- **Main.** Same project and same list of interrupts. PC only: the main chip's copy of the second force engine, the ten-profile
  defaults and reset, most of the Tuner's `67` messages, and the Xbox button map. PS5 only: a chip on SPI1 (PA4 to PA7) where the PC
  build talks to its console chip by I2C. That it is Sony's counterpart is inferred. We don't look into what either chip does.
- **Motor.** Same effects engine and the same endless wait when the chip's supply sags (`0x0800b3ec` here, `0x080061e8` there). The
  force loop, position reading, filters and start-up differ too much to pair up. No reason was found in the text of the code.
- **Radio and rim.** The same programs with other settings. Most of the "numbers" group is the maker's library at other addresses.
- **Shifter.** Two versions of the gear learning. The rest is a different math library.

An older note said 30% of the PS5 base file's blocks also appear in the PC file. That is a count of bytes and says little about code.

## The pedals image inside the base file

24 KB at file offset `0x42000`, identical in the PC and PS5 files. It is an **older or smaller build of the pedals program 1.04**, not a loader
(EV-265). Of its 216 functions 196 are the same as in 1.04. The one real difference in its main routine is that it doesn't update its own
loader, and it carries no loader copy. What the base uses it for isn't settled. Nothing in the main program was seen reading it.

## Which differences can be shown by running them

| Difference | How |
|---|---|
| Settings for the motor in older builds, force loop | `motor_bench` (EV-182, EV-186 to EV-188) |
| Pedals with and without the loader check | Run both start routines with a changed loader in flash |
| PS5 and PC motor force loop | `motor_bench`, once the PS5 addresses are listed |
| Radio settings, rim settings | Not yet: no simulator for these chips |

## Older PC versions

Not compared by function yet. 1.7.8, 1.9.x and earlier need their update files, which aren't in the archive this was read from
(EV-178 lists what the owner has).

## KD3

A different product. Not analysed.
