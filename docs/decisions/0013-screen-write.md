# Decision 0013: putting our own look on the wheel's screen

Date: 2027-01-01 · Status: **accepted** by the owner on 2027-01-02 ("Yes, build it into test 14"). It allows the code. Each write is started by the owner in the app.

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

Part Two of the stock Tuner writes all four screen files again: 14, 16, 22 and 23 (EV-356). Then the stock pages show, and our pictures lie unused in
48 to 59. The screen's own recovery (Share, Menu and Xbox held) opens the same route when the pages are broken.
**Part Two worked on the owner's wheel on 2027-01-02, and every page looks normal (EV-396).** It was not tried with broken pages.
Part Two and our writer both need stock's main program on the wheel, because only that passes screen files on.

## What we don't know

| Question | If it goes badly | What settles it |
|---|---|---|
| Has the screen's memory 16 MB? | With 8 MB our pictures land on slots 16 to 27. All of those are stock pictures or settings that Part Two writes back (EV-356) | Step 1 of the writer: our pictures alone may change nothing on the screen. If something changes, stop and run Part Two |
| Does the screen take our files? | Blank or torn pages until Part Two | Writing them |

## What is built

`src/openvelocity/screen_update.py` sends what the Tuner sends, in two steps with a look at the screen in between, and asks until each block is written.
`ScreenLink` in `real_link.py` connects it to a real wheel, from the app's Firmware page, under these rules (EV-398):

| Rule | How it is kept |
|---|---|
| Only while stock runs | Refused otherwise. Only stock passes screen files on |
| Only our two files | By SHA-256, `screen_update.APPROVED` |
| Only the planned places | A gate checks every message: slots 48 to 59 or slot 14, one spare block for emptying the buffer, the question, and one restart at the end |
| Pictures first | The pages button stays off until the pictures are written, and the app asks for a look at the screen in between |
| Started by a person | A confirmation for each step, as for the chips ([0016](0016-test-release-and-the-app.md)) |

Rehearsed through stock's own main program with `python -m openvelocity.vwheel.screen_install`. It has never written to a real screen.

## Proposed order

1. Done: our main program is seen over USB on the real wheel, then stock goes back on.
2. Done on 2027-01-02 (EV-396): the owner runs the Tuner's **Part Two** once while USBPcap records, as in step 1 of the [install guide](../install-guide.md). It tries the way back before we need it,
   and the recording shows whether the screen answers as we think. This compares it, offline, and its printed result may be shared:
   `python -m openvelocity.screen_recording CAPTURE.pcap TUNER_FILES`.
   The real screen answers as we thought. When it is busy, the Tuner sends the write message again, and now our writer does too.
3. Done on 2027-01-02: the owner accepted this decision, and the connection is built.
4. With stock on the wheel: our pictures, a look at the screen, our pages, a look again. Then our main program. Each has its own yes.
