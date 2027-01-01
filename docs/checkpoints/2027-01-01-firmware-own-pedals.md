# Our own pedals program

**Changed.** The pedals' chip has a program of ours (`openfw/pedals/`). The rim's USB part moved to `openfw/plug/` and serves both. `vwheel/pedals.py` models the chip
with its converter filling memory by itself. `check.py` reads the pedals program too, and refuses any write into its loader.

**Verified, in simulation.** `own-pedals`, `own-pedals-compare`, `own-pedals-install` and `own-pedals-back` pass (EV-367, EV-368). The last two run the maker's whole
pedals loader, which the owner's file carries: it installs ours, comes back in update mode after a power cut, and puts stock back. `tests/test_own_pedals.py`: eleven
planted mistakes are caught. The rim's runs pass after the move.

**Found.** Stock's pedals rewrite their own loader at the first start after every update (EV-369). Our simulated flash kept its start bit set, which made a second
erase hit the page before; corrected. The pedals page named the wrong pin for the loader. The owner has never seen a USB socket on the rim, so the rim page was
wrong about a cable (EV-366).

**Written from.** The pedals page, filled in from reading and running stock's program: pins, steps, limits and messages. No code is copied.

**Open.** It has never run on a chip. The pedals do have a USB plug that works on a computer, the owner says (EV-370). Without opening it, we know no way to put a program on the rim.
Next: the motor (B-12), simulation only.
