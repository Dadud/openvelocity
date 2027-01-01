# Rim, standard and F1 style

Read from the stock programs (EV-251, EV-253). The standard rim's program also runs on a simulated chip (EV-244, `stock-rim`).
Nothing here has been seen on a wheel. The functions are in
[rim.tsv](functions/rim.tsv) and [rim-f1.tsv](functions/rim-f1.tsv).

## Chip

WCH CH32V20x (library text `CH32V20x_BLE_LIB_V1.1`), program at `0x08008000`. `RecoverRimSampler.java` reads its
button routine.

## Inputs

One task does all of this every 6 library ticks, about 3.75 ms (tick length inferred):

- Buttons, straight from the pins.
- Two paddles on converter channels 9 and 12. The program averages 30 places but only 6 are ever filled, so it sends a fifth of the
  reading, 0 to 819.
- Two dials, counted by timers 3 and 4 over 11 rounds. Turned back across the place it started from, a dial loses one count (EV-365). Each movement is then repeated in 8 to 14 messages, so the base has to count it
  once (EV-245).
- 20 lights on PA3, only sent when something changed. The first three stay dark. Lights 7 and 15 get a fifth of the color and never go out. Yellow (150, 150, 0)
  until the base sends a color (stock's main program does, 200 times a second, its own yellow 234, 234, 0; EV-374), and blinking 0.45 s on and off once 350 messages went unanswered. After "switch off" it stays dark (EV-362).

## Messages

| Direction | Bytes |
|---|---|
| to base, every 5 ms | `24 01 02 01`, buttons, paddles, dials, sum; 16 bytes |
| to base, pairing | `87` and the chip number |
| from base | `24 0f` light colors, `24 01 01 01` switch off |

Holding SELECT for about 1,200 rounds (4.5 s, inferred) starts pairing. SELECT is PB12.

**F1 style rim:** starts with `24 02`. It has three 12-position switches read as voltages, and its `24 0f` light data comes in
four parts of up to 33 bytes.

## USB

**The socket** is at the back of the rim, behind the lower-left knob: in the Tuner's drawing (EV-375), and the owner found it (EV-380).
The program has a USB part that makes either rim a USB device of its own: a 20-byte report. `64 fe 01` writes `0x12345678` to `0x0801f800` and
restarts into the rim's loader (also seen in simulation, EV-364). By the drawing, that is how the maker updates a sold rim. The Tuner then looks for `10F5:9699` (F1 style: `7108`) and sends the same messages as to the pedals (EV-381). In normal use the rim is `11FF:F215`. **The
loader is in no file we have**, and nobody has seen its answers. A second routine does the same when three bytes in memory
read `d1 38 07`. No button puts anything there in simulation, so what does isn't known.

## Start-up, interrupts, saved data

- **Start:** USB clock, USB, buttons, lights, dials and paddles, chip number, radio library, rim link, input task.
- **Interrupts** (number): USB (36), timer 3 (45), wake-up clock (57), USB wake (58), radio library (63, 64).
- **Saved:** the update mark at `0x0801f800` and the library's data at `0x08077c00`. The link address isn't saved; it comes from
  the chip number.
