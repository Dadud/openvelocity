# Firmware checkpoint: Part Two recorded on the real wheel

Date: 2027-01-02 · Branch/PR: claude/project-thread-fp5up5 · Author: claude-agent

- The owner ran the Tuner's Part Two and recorded it. 126 blocks, all confirmed, and every page looks normal (EV-396).
- The checker gave two false alarms: it took a repeated write message for an empty block. Fixed, with a test.
- Our screen writer now sends the write message again when the screen is busy or silent, as the Tuner does.
- Verified: tests, and two blocks of each step through stock's own program in simulation. The fixed checker hasn't been run on the real recording.
- The owner accepted decision 0013. The connection is built and in the app (EV-398).
- Open: the owner presses the two buttons and looks at the screen.
