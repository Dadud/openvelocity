# What we used to believe

Kept so nobody walks the same path twice. Add a row whenever a stated fact, plan or decision is replaced.
Evidence rows are never edited: a new row corrects the old one.

| Date | We said | Now | Why |
|---|---|---|---|
| 2026-12-30 | EV-007: the shifter program starts at `0x08014000` | `0x08010000` | EV-121: the whole program decompiles there |
| 2026-12-30 | EV-095: the motor chip is an STM32F1 | It isn't; Nations N32G455 is the best match | EV-158: floating point, four converters |
| 2026-12-30 | EV-100: the wheel doesn't check images | Unknown | EV-104: only standard methods were ruled out |
| 2026-12-30 | EV-110: update messages share one packet for erase and finish | Separate packets, numbered blocks | EV-148, EV-149 |
| 2026-12-30 | EV-150: entering update mode always erases part of the main program | Only in console mode | EV-164 |
| 2026-12-31 | EV-151: the loader reads Menu and View | It sets them up; the known part never reads them | EV-200 |
| 2026-12-31 | The update model always recovered after a power cut | It depends on what the loader does with its note | EV-195; C-02 |
| 2026-12-31 | The radio sends the 55-byte frames | Likely. Only their layout is known | EV-141, EV-142; C-04 |
| 2026-12-31 | Wi-Fi is on UART4 | Its port is unknown; the address given is the display's | EV-170; C-05 |
| 2026-12-31 | The board with the BOOT pad is "RP2040-class", so files can be dragged onto it | Unknown chip, no such route | C-06 |
| 2026-12-31 | Two of our tests agreeing on one interpreter proves equal behavior | Now also checked against another emulator | EV-201; C-03 |
| 2026-12-31 | Wi-Fi's port is unknown | UART4 after all, on PC10 and PC11 | EV-254 |
| 2026-12-31 | The radio only "likely" sends the 55-byte frames; its messages are 64 bytes | It builds and sends them. The 64-byte ones are accessory updates | EV-250, EV-255 |
| 2026-12-31 | The motor's outputs are on timer 8 | Timer 1; the timer 8 code is an unused copy | EV-257 |
| 2026-12-31 | The motor force loop runs every 2 ms | Every 0.9, 1.8 or 2.5 ms | EV-257 |
| 2026-12-31 | The rim is linked by Bluetooth | By the chip maker's own 2.4 GHz mode; Bluetooth is for the phone app | EV-251, EV-252 |
| 2026-12-31 | The image inside the base file may be a loader | An older pedals program | EV-265 |
| 2026-12-31 | Settings format 1, 44 bytes | Format 2, 112 bytes | Decision 0007 |
| 2026-12-31 | EV-130, EV-163, EV-167, EV-192: main program times in milliseconds (power button 2.5 s and 30 s, own buttons 200 ms, timeouts 5 s, gentle end stop 20 s) | A tenth of that | EV-226: its clock counts 0.1 ms |
| 2026-12-31 | EV-205: 83 of 200 possible wheels switch off in a full wall hit | 55, with the adapter's rating | EV-227 |
| 2026-12-31 | Holding POWER cuts all force after 0.3 s | Works as in stock, no cut | Owner's choice, v1 target |
| 2026-12-31 | Menu and View together at power-on probably open update mode | View alone, held while USB is plugged in (Menu for an Xbox, says the vendor) | EV-324, EV-325; A-23 |
| 2026-12-31 | EV-224: stock is ready after 0.2 s, and restarts for ever without an answer from the console chip | About 4.3 s; it restarts once and waits for its button | EV-232: the chip model ended stock's waits too early |
| 2027-01-01 | The motor chip follows the update message into its loader | It passes it on and keeps its force until its power goes | EV-235; our main program, the stand-in |
| 2027-01-01 | The position sensor is selected by PC10 and is an MT6835 (EV-159) | PE10, and its framing fits an MT6701 | EV-238; A-07 |
| 2027-01-01 | The stand-in motor chip gives the force stock would | Stock's own program gives up to 1.7 times as much below full. The stand-in now follows it | EV-234, EV-241; A-38 |
| 2027-01-01 | EV-186, EV-187, EV-190: a new force every 10 ms, weak forces dropped after 1 s, ramps of 10 to 50 ms | A tenth of each time | EV-241: that clock counts 0.1 ms; `motor_bench`, part2-motor |
| 2027-01-01 | EV-186, EV-234: the motor program asks for 6000 units at most | 7600. Shares of 6000 in EV-234 are 27% higher than shares of the limit | EV-241 |
| 2027-01-01 | EV-227: 55 of 200 possible wheels switch off in a full wall hit | 40, with stock's own curve and timing | EV-243 |
| 2027-01-01 | The stand-in's springs worked without the sliders, and the game's overall gain counted | As stock: the sliders scale them, the gain does nothing | EV-242 |
| 2027-01-01 | EV-253: the rim averages a paddle over 30 readings | It fills 6 of the 30 places, so a paddle arrives as a fifth of its reading | EV-244, EV-049 |
| 2027-01-01 | Our main program adds up every dial value it gets | One movement is one click, then that dial rests for 100 ms | EV-245: the rim repeats each movement |
| 2027-01-01 | EV-195, EV-207: the loader answers each packet with `01`, its command and `00` | `01 99 00` and five more `99`, nothing for the radio's packets (pedals loader) | EV-249 |
| 2027-01-01 | EV-249, for the base: one answer per packet, nothing for the radio's | Every packet is answered, radio included, and an erase a second time with `07` when it is done | EV-341 |
| 2027-01-01 | The simulated USB part tells the computer it is there by itself | The program has to switch that on, as stock does. Our first build didn't, and the real wheel stayed invisible | EV-347, EV-348 |
| 2027-01-01 | The rim's message starts `24 01 03 01`, and a button combination opens its loader | `24 01 02 01`. What triggers the second way is unknown: no button does in simulation | EV-362, EV-364 |
| 2027-01-01 | EV-366: the rim has no USB socket, so it isn't updated over a cable of its own | It has one: the Tuner has a drawing of it and the owner found it | EV-375, EV-380 |
| 2027-01-01 | EV-262: the pedals program rewrites its loader if it differs | It does so at the first start after every update, without looking | EV-369 |
| 2027-01-01 | EV-181: the motor chip burns off extra voltage above about 24 V, and above 45 V is a fault | It starts 24 V above the voltage at switch-on, near 48 V, and above 45 V only sets a flag. The wall-hit results stay the same | EV-371 |
| 2027-01-01 | Our main program 0.1.2 is the build to install | 0.1.3: it also sends the rim its color and switches it off | EV-374 |
| 2027-01-01 | The pedals loader is asked for by pin PC12 (our pedals page) | PB12, as EV-152 had it | EV-368 |

## Plans and decisions replaced

| Was | Now |
|---|---|
| Host tools first, firmware a "stretch objective" (research roadmap, decision 0002) | Our own firmware and the app ship together (decisions 0005, 0006) |
| Task lists in STATUS, ROADMAP and the research roadmap | [Backlog](backlog.md) |
| Motor work only in a last phase | Offline analysis and simulation any time; nothing energized (unchanged) |
| A first flash that reads the wheel's memory out | Dropped by the owner |
| The Tuner's Part Two writes two screen files, 14 and 22 (EV-020) | It writes four: 14, 16, 22 and 23 (EV-356) |
| A spare wheel proves recovery before the first flash | No spare wheel; a read-only backup comes first (decision 0010) |
| Stock marks its first 15 settings to the motor chip | The mark says that a rim is there (EV-389) |
| An install from the app opens a second window and asks for a typed sentence | One window and a button ([decision 0016](decisions/0016-test-release-and-the-app.md#updates-from-the-app)) |
| The app puts a BeamNG setup under our own USB number | Our test build shows stock's number ([decision 0018](decisions/0018-the-stock-usb-number.md)) |
| The radio chip's ports 2 and 3 interrupt as 34 and 35 | 33 and 34 (EV-358). Our simulated chip had it wrong too, so stock's radio hung there on any message on port 2 |
| A fully open radio needs a whole other Bluetooth program; keep stock | Not for the rim: a public driver covers that link ([our radio program](firmware/own-radio.md)) |
| The first refused radio erase was likely the open Tuner (EV-395) | It happened again at the same moment. Likely the radio can't be erased when update mode is entered from our program (EV-397) |
| The Tuner asks again until the screen answers, whatever it says (EV-356) | When the screen is busy or silent, it sends the write message again and then asks (EV-396) |
