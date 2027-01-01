# Our tool wrote to the real wheel

**What happened.** The owner put stock's main program over itself with `real_link.py`. One try, 13 seconds in update mode, back on 1.92 (EV-344).

**Changed after it.** Messages go at the stock Tuner's pace, 30 ms apart, because nothing reads the flash back to show that 3 ms was fine
everywhere. The tool asks for the rim to be turned when it doesn't hear the wheel: our program is silent on a still wheel, and the old tool
could have refused to put stock back.

**Checked.** In simulation: the three steps with stock's own programs, plain and with a power cut halfway through each. Tests for both changes.

**Open.** The owner's check by hand of stock. Step 3, our program, needs its own yes. Why stock starts alone after an update on the wheel and waits
for its button in simulation.
