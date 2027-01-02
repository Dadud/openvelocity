# App checkpoint: a refused radio erase

Date: 2027-01-02 · Branch/PR: claude/project-thread-fp5up5 · Author: claude-agent

- On the real wheel, test 12's first message, the erase for the radio, was refused (EV-395). Nothing of ours was written. The stock Tuner was open.
- The tool now looks for the Tuner at the start, right before update mode, and once it holds the wheel in update mode. It also knows the Tuner by its Store package.
- A refusal names the chip or block and the exact answer.
- Verified: made-up wheels. Not verified: on the real wheel, and that the Tuner was the cause. The part of the loader that takes update messages isn't in any file we have.
- Open: does the stock Tuner's Part One bring everything back? If it does, our next try should start with the Tuner closed.
