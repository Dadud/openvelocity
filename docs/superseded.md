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
| 2026-12-31 | Settings format 1, 44 bytes | Format 2, 112 bytes | Decision 0007 |
| 2026-12-31 | EV-130, EV-163, EV-167, EV-192: main program times in milliseconds (power button 2.5 s and 30 s, own buttons 200 ms, timeouts 5 s, gentle end stop 20 s) | A tenth of that | EV-226: its clock counts 0.1 ms |
| 2026-12-31 | EV-205: 83 of 200 possible wheels switch off in a full wall hit | 55, with the adapter's rating | EV-227 |
| 2026-12-31 | Holding POWER cuts all force after 0.3 s | Works as in stock, no cut | Owner's choice, v1 target |

## Plans and decisions replaced

| Was | Now |
|---|---|
| Host tools first, firmware a "stretch objective" (research roadmap, decision 0002) | Our own firmware and the app ship together (decisions 0005, 0006) |
| Task lists in STATUS, ROADMAP and the research roadmap | [Backlog](backlog.md) |
| Motor work only in a last phase | Offline analysis and simulation any time; nothing energized (unchanged) |
| A first flash that reads the wheel's memory out | Dropped by the owner |
