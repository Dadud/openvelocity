# 2027-01-01: the panel program from the app

**Changed**

- `installer.PanelInstaller` and `real_link.py --part panel`: the panel's program, ours or stock, and then our main program again. Only on a wheel
  that runs OpenVelocity. The gate takes the panel only after it was chosen; radio and motor stay refused.
- Our panel program lights the panel green for the first second. Nothing else tells it from stock's.
- The app has a Control panel section while the wheel runs ours.
- The package's texts for panel and pedals were swapped. Corrected.

**Checked, in simulation** (EV-385): see the evidence row. The loader is our stand-in, because its first 5.6 KB is in no file.

**Open:** whether the panel's real loader takes a program after our main chip asked for it. The stock Tuner did this on the owner's wheel with stock's programs (EV-341).
The owner installs it, after the wheel tests.
