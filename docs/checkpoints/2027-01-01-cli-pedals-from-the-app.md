# 2027-01-01: our pedals program from the app, and how the rim is updated

**Changed**
- The app's Firmware page has a part for the pedals, with a connection that can't reach a wheel ([decision 0016](../decisions/0016-test-release-and-the-app.md#the-pedals)).
- Our pedals program goes back to the loader by itself if no computer can reach it (EV-383).
- The app names the second rim dial, E2. The owner found it nameless on the real wheel (EV-379).
- The rim has a USB socket (EV-380), and the Tuner's messages for it are read (EV-381).
- Our rim program has the same trial start (EV-384), and the app shows a rim plugged in by USB. It only looks.

**Verified, in simulation:** stock to ours and back with the maker's own pedals loader, with a power cut, a stopped app and a lost answer (EV-382). `test_pedals_link.py` runs the same tool on made-up pedals.

**Open:** everything on real pedals. For the rim: its loader has never been seen.
