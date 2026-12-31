# 2026-12-30: firmware, our own main program, controls only

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Findings

- EV-160, EV-161: pins, clocks and links of the main chip.
- EV-162: the full message set between the main and motor chips, read from both ends.
- EV-163: stock ignores button taps shorter than 200 ms, and PA0 is likely the power button.
- EV-164: in PC mode, `67 64` erases nothing. Corrects EV-150.
- EV-165: our main program sends the same buttons and steering as stock in simulation.

## Changed

- New `openfw/main`: a USB game controller with every control, no force feedback yet.
- Start-up code shared by the panel and main programs moved to `openfw/common`.
- `thumb_sim` knows byte swaps and count-leading-zeros.

## Verified

- 25 new tests, including a simulated computer. Fourteen bugs planted on purpose were all caught.

## Open

- Force feedback, the display, the F1-style rim, Wi-Fi and headphone audio.
- A USB number of our own. The current one is for private testing and must not ship.
- Real clock and USB behavior after the loader hands over. Needs spare hardware.
- For the owner, listening only: hold POWER, then K-DRIVE, for one second each and see
  whether GUIDE or ENGINE shows up.
