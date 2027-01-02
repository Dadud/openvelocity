# App checkpoint: a refused radio erase

Date: 2027-01-02 · Branch/PR: claude/project-thread-fp5up5 · Author: claude-agent

- On the real wheel, test 12's first message, the erase for the radio, was refused (EV-395). Nothing of ours was written. The stock Tuner was open.
- The tool now looks for the Tuner at the start, right before update mode, and once it holds the wheel in update mode. It also knows the Tuner by its Store package.
- A refusal names the chip or block and the exact answer.
- Verified: made-up wheels. Not verified: on the real wheel, and that the Tuner was the cause. The part of the loader that takes update messages isn't in any file we have.
- Later that day it was refused a second time at the same moment, so the Tuner is probably not the cause (EV-397). The radio and panel now go on from stock only.
- Open: does that help? And does the stock Tuner's Part One bring everything back? The owner was back on stock after the second time.
