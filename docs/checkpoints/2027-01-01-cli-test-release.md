# 2027-01-01: a test release with the app, updates from the app, and settings on a real wheel

**Changed**
- The app has three pages: Live, Settings and Firmware. It finds the wheel again by itself. Firmware opens the install tool in a window of its own.
- Settings of a wheel that runs our firmware can be changed from the app ([decision 0016](../decisions/0016-test-release-and-the-app.md)).
- The firmware file holds all six programs. Only the main one can be installed; the motor's is locked.
- `tools/make_release.py` makes one folder that starts with a double click.

**Verified:** on made-up wheels (`test_updates.py`), with our compiled firmware on the virtual wheel (EV-377), and the install tool from stock to ours and back with the real stock file. On
Windows the double click, the pages and the window opened as administrator are tried by the build machine, which has no wheel.

**Open:** everything on the real wheel, first of all whether Windows sees our program (EV-348).
