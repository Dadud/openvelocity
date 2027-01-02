# CLI checkpoint: BeamNG knows our wheel

Date: 2027-01-01 · Branch/PR: claude/project-thread-fp5up5 · Author: claude-agent

- EV-386: why BeamNG had no binds and weak force with our firmware. Half of it is the game's fallback strength, the rest our own 25%.
  Why 100% changed nothing for the owner is open.
- EV-387: the Windows program ran and installed on the owner's wheel. The panel was not touched, because its button is a separate one.
- Changed: `games.py` and a "Set up BeamNG" button on the settings page. It reads the game's own file for the stock wheel from the
  player's disk, puts it under our number, keeps buttons the player bound, and keeps the old file. Nothing of the game is in git.
  "Strengths as in stock" fills in 75, 50 and 50. The save button says when something isn't saved. The firmware page numbers the
  wheel, the panel and the pedals, and every button names its part.
- Verified: `tests/test_games.py` on made-up folders, and the joining on the game's real file. Not tried in the game.
- Open: what the wheel's screen says after saving 100%, and how many of its ten lights come on in a corner.
