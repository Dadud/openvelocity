# 2026-12-31: firmware, the control panel on a computer's USB port

- **Branch:** `firmware/panel-usb`
- **Author:** claude-agent

## Findings

- EV-300: the panel, plugged into a PC by a C-to-C cable, did not show up at all.
- EV-301: its stock program always starts a USB joystick called "MH32 Keybord".
  [Details](../firmware/part3-panel.md#usb).

## Verified

- EV-300 on the owner's PC, reading Windows' own port status only. Nothing was sent to the panel.
- EV-301 by reading the program. It was not run with USB in simulation.

## Open

- Try a known USB-C device on the same cable and port, and turn the panel's plug over. Waits for the owner.
- No USB-A to C cable yet: it puts 5 V on the plug unasked, and the plug's wiring is unknown.
