# Firmware checkpoint: 0.1.5, force detail

Date: 2027-01-02 · Branch/PR: claude/project-thread-fp5up5 · Author: claude-agent

- The owner wants fidelity, not more force. Stock's motor program flattens changes above half force to a third (EV-392).
- New per profile: "Force detail", like stock (the default) or true to the game. It never asks for more than stock would at any level. Old settings files still load.
- Smoothing 0 never reaches the motor chip (EV-393).
- The app shows about how many force updates a second a game sends. If that is low, filling in between updates is the next step.
- The owner asked to unlock the motor program. Declined: the [safety gate](../safety.md#path-out-of-these-prohibitions-roadmap-gates) isn't met.
- Verified: force, menu, identity and companion tests for the change; the install there and back with `vwheel.install --real-tool`, steps `ours chips-ours chips-stock stock`.
- Open: how it feels on the wheel.
