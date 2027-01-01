# The install tool after the recorded reinstall

**Changed.** After an erase the tool waits for the wheel's second answer, `07` (EV-341). It hears the wheel through USBPcap (`cable.py`), because
Windows may hide 8-byte answers (EV-342). The simulated loader gives the same answers as the recording, and the checker counts `07` as good after an erase only.
The guide has the `listen` command and what the owner's run taught about the recorder.

**Checked.** With tests and in simulation only. The three steps of the guide were rehearsed again with stock's own programs, plain and with a power cut, a
stopped tool and a lost answer halfway: stock was back each time (seed 0). Ten planted mistakes, nine caught; the tenth showed a needless
rule, which is gone.

At the wheel: the new checker agrees with the recording, and `listen` heard 2417 messages in 10 s, none later than 12 ms (EV-343).

**Open.** Hearing the wheel in update mode can't be shown before step 2 writes. Every write needs its own yes.
