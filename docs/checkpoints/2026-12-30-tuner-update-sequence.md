# Tuner checkpoint — stock firmware update sequence

Date: 2026-12-30 · Branch: `main` (owner's choice until the first release) · Author: Claude (AI agent, for the owner)

- The owner's goal is restated in decision 0005: no release without custom firmware and a
  companion app.
- Found the base update sequence and its four image parts (EV-093), with no signature or
  checksum added by the app (EV-094). See [firmware update](../protocol/firmware-update.md).
- Not known: whether the wheel checks images, which part runs the menus, and recovery.
