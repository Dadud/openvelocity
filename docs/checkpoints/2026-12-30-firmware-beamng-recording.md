# Firmware: recording BeamNG's force to catch a shut-off

`tools/beamng/record.py` logs the force BeamNG sends next to the wheel's own reports, and notes
when the wheel disappears and returns. It uses the game's local connector, listens to the wheel
only, and can cap the game's force below the player's setting.

**First session.** No shut-off, but it only covered a 50% cap: 67 seconds of driving and 17
crashes. Two crashes turned the force right round within 10 ms (EV-191), as assumed in EV-190.

**Next.** Repeat at the owner's normal force:
`python tools/beamng/record.py --steps 100`. The recorder stops after one shut-off.
