# Firmware patches

Our own changes to the stock base firmware, tested in simulation only. **Nothing here has run
on a wheel, and nothing here can send anything to one.** No vendor code is stored: a patch
holds our bytes, their addresses, and hashes of the stock bytes they replace.

| File | What it is |
|---|---|
| `select_latch.c` | Source of the SELECT latch |
| `select-latch.json` | The patch: a 6-byte hook and the compiled handler |
| `build.sh` | Compiles the source and prints the bytes for the JSON file |

## The SELECT latch

- On the main dash, SELECT gives the D-pad to the wheel's screen. SELECT on the dash again
  gives it back to the game. (Stock SELECT does nothing on the dash.)
- While it is on: down opens the menu and moves to the next item, up to the previous one,
  right confirms, left goes back, and the game sees the D-pad as released.
- While it is off, everything works as stock. The random-frame tests compare it with the stock code.
- To turn it off from inside a menu, go back to the dash first.

Not done: there is no sign on the screen that the latch is on, and the latch can stay on
through a restart that doesn't cut the power.

## Try it on a file

```sh
python -m openvelocity.fwpatch tools/firmware-patch/select-latch.json YOUR_STOCK_FILE -o generated/patched.bin
```

The tool refuses any input except the exact stock file, any change to the motor controller or
the radio, and any result that differs outside the declared bytes. Never commit the output.
`tests/test_fwpatch.py` runs the handler alone, and also runs the real stock code before and
after the patch when a private copy of the firmware is configured.
