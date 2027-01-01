# The build for the first install

**Changed.** Decision 0012 is accepted and `real_link.py` is the connection it allows. The install guide has the exact build, its fingerprint
and the commands. `update_recording` compares a recorded stock update with our plan, and it and the simulated loader follow what the pedals
loader answers (EV-249).

**Checked.** In simulation only. The build passed every logic, timing and recovery scenario, also with stock's panel, motor, radio and rim
programs, but for the noise scenario, which fails on purpose. 22 drives against stock: 20 within 1%, two explained (EV-248). The three steps of
the guide with the new connection, from and to stock's own programs (EV-331). Eight mistakes planted in `real_link.py`, all caught by its tests.
At the wheel, by the owner: the power button and the turn at switching on (EV-329, EV-330).

**Open.** Whether Windows passes on an answer that is a byte short: the recording of step 1 shows its length. The Windows calls have met a
file, never a device. Every write needs its own yes.
