# 2027-01-01: the app as a Windows program

**Changed** ([decision 0017](../decisions/0017-a-windows-program.md))

- `OpenVelocity.exe` with its own window and icon. No browser, server, command window or installed Python. Built by `tools/build_app.py`.
- Installs run in a second window of the same program, as administrator: the warning, the sentence to type, how far it is, and no closing while it writes.
- The stock files can be chosen in the app, which keeps exact copies in its folder "stock".
- `make_release.py` packs the built program. The `OpenVelocity.cmd` start is gone.

**Checked**

- `tests/test_desktop.py`, and CI job `program` on Windows: built there, all files marked as downloaded, all three pages and the update window opened and read.
- The pages in Chromium with the simulated wheel, including the sentence and the progress.

**Open**

- It has not run on the owner's PC, and no install has been done from the new window. Windows' question for administrator rights was not seen from it.
- The zip for the owner is built on Linux from the same source and the same pinned parts. The starter in it comes from another version of the compiler than the one CI started.
- Not signed, so Windows may warn at the first start.
