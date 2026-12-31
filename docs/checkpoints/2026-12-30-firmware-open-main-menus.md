# 2026-12-30: firmware, menus and settings in our main program

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel, and no motor was involved.

## Findings

- EV-170 to EV-172: USART2 is the display, with the commands, pages, variables and limits stock uses.
- EV-173: two flash pages that stock's main program doesn't refer to.
- EV-174: our display messages match stock's.
- EV-175: habits of other open wheel firmware. [Which ones we took](../related-work.md).

## Changed

- `openfw/main`: `display`, `menu` and `settings`. SELECT switches the D-pad and second dial
  between the wheel's screen and the game.
- `openvelocity.settings`: the same settings for the companion app ([decision 0007](../decisions/0007-one-settings-format.md)).
- Force fades in over half a second. Holding POWER takes it away after 0.3 seconds.
- An effect with duration 0 is endless. Unchanged reports are resent when the computer asks for it.

## Verified

- 29 new menu tests, plus new force and USB tests. Of 21 bugs planted on purpose, three got past
  the first version of the tests; the tests were strengthened and now catch all 21.
- Power cut at each step of a save: at most that one save is lost.

## Open

- **The real display has never received these messages from us**, and real flash wasn't tested.
- The base loader part we don't have might use the two flash pages. Check on spare hardware first.
- An erase cut short could leave a page we refuse to touch; settings would then no longer be saved.
- Holding POWER is software. It isn't an emergency stop and doesn't change the motor safety gate.
- Next: the companion app for these settings.
