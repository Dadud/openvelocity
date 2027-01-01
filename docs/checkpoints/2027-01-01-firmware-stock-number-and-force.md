# Firmware and app checkpoint: 0.1.4, stock's USB number and the weak force

Date: 2027-01-01 · Branch/PR: claude/project-thread-fp5up5 · Author: claude-agent

- The owner's choice: our test build shows stock's USB number, so BeamNG uses its own map. The app's BeamNG button is gone ([decision 0018](../decisions/0018-the-stock-usb-number.md)).
- Two differences from stock found while looking for the weak force, both fixed: the unit of an effect's direction (EV-388) and the mark that a rim is there (EV-389).
  The first is the likely cause, by reasoning only. Nothing here can show what Windows does with it.
  The second made our wheel resist turning half as much as stock; now both ask for the same in simulation. It doesn't touch the force BeamNG uses.
- The wheel's own screen said 100% when force stayed weak (EV-390), so "not saved" is ruled out.
- The app shows the strongest push a game asks for, its direction and gains, once a second. That tells next time where force is lost.
- One install button: our main program, and the panel's as well on a wheel that runs ours. Pedals keep their own cable and button.
- Verified in simulation with `python -m openvelocity.vwheel.install generated/openfw --real-tool --stock FILE`, steps `ours panel-ours panel-stock stock`, and
  `--fault "power cut"` with `ours panel-ours`.
- The owner asked to skip tests on the wheel between versions and to do one big test before a public build.
- Open: whether force is right on the real wheel, and what the stock Tuner does when it meets ours (keep it closed).
