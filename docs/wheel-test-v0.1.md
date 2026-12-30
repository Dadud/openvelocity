# Wheel test list for v0.1

What is ready to try on the real wheel. OpenVelocity only listens in every step and has no
way to write to the wheel. The only things that change are ones you change by hand, and each
step says how to undo it. Close games first and keep hands off the rim.

Start `python -m openvelocity monitor` and leave it running for steps 1 to 4. It shows
buttons, profile changes and setting changes by name.

| # | Do this | Expect | Undo |
|---|---|---|---|
| 1 | Look at the profile slot on the wheel's screen | It may differ from before: the last session ended on slot 1, having started on slot 0 (numbers as the wheel sends them) | Pick the profile you normally use |
| 2 | Turn D1 one click right. Wait, then do D2, then D3 | `monitor` names what each dial changes, or stays quiet | One click left after each |
| 3 | Note the K-Drive setting on the screen, then tap K-Drive once | Unknown; it may change force feedback or the profile | Tap until the noted setting is back |
| 4 | Optional, with the shifter attached: move through the gears | `GEAR_1` and so on | Return to neutral |
| 5 | On a Linux PC: follow the README's Linux section, then run `info`, `doctor`, `monitor` | The same results as on Windows | Delete the udev rule file |

Skipped at the owner's request: more power button tests.
