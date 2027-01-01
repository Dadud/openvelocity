# Our tool wrote to the real wheel

**What happened.** The owner put stock's main program over itself with `real_link.py`. One try, 13 seconds in update mode, back on 1.92 (EV-344).

**Changed after it.** Messages go at the stock Tuner's pace, 30 ms apart, because nothing reads the flash back to show that 3 ms was fine
everywhere. The tool asks for the rim to be turned when it doesn't hear the wheel: our program is silent on a still wheel, and the old tool
could have refused to put stock back.

**Added, the owner's idea.** Stock with one byte changed, so that the dash should show V9.92 (EV-345). It asks whether the loader starts a program that
isn't the maker's, before ours is tried.

**Checked.** In simulation: the three steps with stock's own programs, plain and with a power cut halfway through each. Tests for both changes.

The changed stock went on and off again, also with a power cut, and ours on top of it.

**Then, on the real wheel.** The owner put the changed stock on. The dash says V9.92 and the wheel feels normal (EV-346). So the loader takes a program
that isn't the maker's.

**Open.** Step 3, our program, needs its own yes. Why stock starts alone after an update on the wheel and waits
for its button in simulation.
