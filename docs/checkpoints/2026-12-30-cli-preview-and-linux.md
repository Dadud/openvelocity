# CLI checkpoint — dash preview and Linux support

Date: 2026-12-30 · Branch: `main` (owner's choice until v0.1 works) · Author: Claude (AI agent, for the owner)

- Merged pull requests 1 to 11 into `main`. The write path in decision 0003 stays a proposal.
- Added: `dash preview` (`skin_preview.py`) draws icons, sliders, rotated icons, text and
  numbers at their initial values. Animation is listed as not drawn.
- Added: `hid_linux.py` finds the wheel through sysfs and reads hidraw with O_RDONLY. It
  never reads the serial.
- Verified: the demo package and all 59 pages of the locally extracted stock resources
  render; no vendor image is committed. Automated tests run on Windows and Linux.
- Open: Linux with a real wheel; how close the preview is to the real panel.
