# 2026-12-30: cli, open-firmware settings in the companion

- **Branch:** `main`
- **Author:** claude-agent

Nothing was sent to a wheel. The settings page only talks to a simulated one.

## Changed

- `openvelocity companion --simulate`: a page at `/settings` for the four profiles, screen
  brightness and the eight menu controls, with export and import of a settings file.
- A save is refused if the settings changed on the wheel meanwhile, and is read back afterwards.
- The local server only answers its own pages. Other websites can't read or change settings through it.
- Fixed: the companion's live controls never worked with a wheel connected, because the reader got
  a function instead of reports. Its old tests passed the reports in directly and missed it.
- `openfw/main`: strengths rise 1% every 20 ms after any change, so a save can't make force jump.

## Verified

- New tests, one of which runs the compiled main firmware behind the app: a saved
  button opens the menu, and a change made on the wheel shows up in the app.
- The page was used in a browser at desktop and phone width.

## Open

- The live-controls fix hasn't been tried with the wheel.
- No link to a real wheel. That needs a way to recognise our firmware, decision 0003 accepted and
  a spare wheel.
