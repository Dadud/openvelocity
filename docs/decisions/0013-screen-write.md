# Decision 0013: putting our own look on the wheel's screen

Date: 2027-01-01 · Status: **proposed**. Nothing here is built for a real wheel, and accepting it would allow the code, not a write.

## Context

The owner asked for a screen design that is ready to flash. The design is done and packed (EV-355). But the screen is a module with its own
memory. Our main program can only choose a page, set its values and its brightness. **New pictures have to be written into the module itself**,
so this is a separate write with its own risk, and not part of installing our firmware.

## What would be written

| File | Where | Holds |
|---|---|---|
| `48_openvelocity.icl` | slots 48 to 59 | Only our own drawings, 2.9 MB. No stock page uses these slots |
| `14ShowFile.bin` | slot 14 | The owner's page file with our eight pages laid out anew. The Tuner writes this file too |

The maker's pictures in 16 and 23 aren't touched. The Tuner sends its own screen files as frames in report 0x24, one 32 KB block at a time
([report layouts](../protocol/tuner-report-layouts.md)). We would use that way and no other.

## Way back

Part Two of the stock Tuner writes slot 14 and 22 again (EV-020). Then the stock pages show, and our pictures lie unused in 48 to 59. The screen's own
recovery (Share, Menu and Xbox held) opens the same route when the pages are broken. **Neither has been tried on this wheel after a changed file.**

## What we don't know

| Question | If it goes badly | What settles it |
|---|---|---|
| Has the screen's memory 16 MB? | With 8 MB, slot 48 could land on slot 16, the maker's pictures, which Part Two doesn't write back | The marking on the chip can't be read without opening. The Tuner's own writes show only low slots. So ours may have to move to slots below 32, if free |
| Does the screen take our files? | Blank or torn pages until Part Two | Writing them |
| How does the wheel answer each block? | A lost block goes unnoticed | A recording of Part Two |

## Proposed order

1. The owner runs the Tuner's **Part Two** once while USBPcap records, as in step 1 of the [install guide](../install-guide.md). It also tries the way back.
2. Build the uploader from that recording, rehearse it on a simulated screen with cuts and lost blocks, and settle the 8 or 16 MB question.
3. The owner accepts this decision and gives a go for the one write.

Our firmware comes first: it has to be seen over USB before the screen is touched, because changing both at once would hide which one is at fault.
