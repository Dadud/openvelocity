# What we still don't know before the first flash

Made on 2026-12-31 from every open row in [assumptions](assumptions.md), the [v1 target](v1-target.md#open-questions) and the
[stand-ins](simulation/fidelity.md) of the simulation. Only what touches the **first flash of our main program** is here. The list says
what is open. The steps are in the [install guide](install-guide.md). It is not a go-ahead: every flash needs the owner's yes.

Not on the way: reading the chips with our own firmware. That work was stopped and is not to be continued.

## The ones that could cost the wheel

| # | Unknown | What we have | What would settle it |
|---|---|---|---|
| 1 | After an update that was cut off, does the wheel come back in update mode? | The pedals loader does it. For the base it is a guess (A-20, A-21) | **A probe** on the main chip. Or an update that really gets cut off |
| 2 | Does holding View still open update mode when the main program is broken? | Seen with stock (EV-324) and with our program, which had no USB (EV-349). Both did start. The vendor offers it as the rescue (EV-325) (A-23) | **A probe**. Or a broken program |
| 3 | Does the loader accept a program that isn't Turtle Beach's? | **Yes**: stock with one byte changed (EV-346) and our own (EV-347) | **Settled** on 2027-01-01 |
| 4 | Does stock go back on over ours? | Byte for byte in simulation, for every loader guess that answers, and by the stock Tuner's way for one that doesn't (EV-225, EV-230, EV-231). On the wheel in one try (EV-349) | **Settled** on 2027-01-01 |

If 1 and 2 both turn out badly, a power cut in the first seconds of an install ends with an opened wheel. If 3 does, number 2 is
what brings stock back. So **number 2 matters most**.

## The ones that could make our program not work

| # | Unknown | What we have | What would settle it |
|---|---|---|---|
| 5 | Does our program start on the real chip? | Starts in simulation from the clock the pedals loader leaves and from stock's 216 MHz, for all three chip kinds stock knows (EV-237). The real chip's marking is unread (A-01, A-02) | **Settled** on 2027-01-01: it starts (EV-347). **USB didn't**, fixed since 0.1.1 (EV-348) and not yet seen on the wheel |
| 6 | Does the real radio get on with our program? | Yes in simulation, with the radio's and the rim's own programs: rim and pedals arrive as they should (EV-240, EV-244). The radio maker's library and the pedals are stand-ins (A-54) | **The next flash**: without USB nobody could see what arrived (EV-347) |
| 7 | Does the real screen? | Commands copied from what stock sends, a stand-in answers. Its pages were drawn with our values from the owner's files (EV-247) | **Settled** for the dash on 2027-01-01 (EV-347). The menu pages weren't opened |
| 8 | Are the two flash pages we save settings in free? | Nothing in stock's main program or most of the loader uses them (A-25) | **A probe**, or the first flash. If not free: our settings are lost, or the loader loses something of its own |
| 9 | Does the loader answer every packet? | **Yes**, all 7,623, and twice after an erase (EV-340, EV-341). The answers are a byte short, so Windows may hide them. Our tool hears them through the USB recorder instead. If it hears none, it stops after the erase, and the stock Tuner has to finish the job (EV-231) | **Settled** on 2027-01-01: our tool heard them while it wrote stock (EV-344) |

## Checked at the wheel

Done by the owner on 2027-01-01. Nothing was sent and nothing was opened.

| # | Check | Result |
|---|---|---|
| 10 | The power button: a tap, a 1 s hold, then hold until it switches off (O-01) | Nothing; ENGINE, which is button 36; off after 3 to 4 s. That fits the 0.25 s and 3 s our program copies (EV-329) |
| 11 | Hands off, switch the wheel on: does it turn by itself, one way, for a few seconds? | It turned to the right, one full turn. Stock's motor program turns one way until it finds the center in simulation too (EV-330) |

## Settled at the desk for this list

| Question | Answer |
|---|---|
| Is there desk work left for this list? | The motor and radio programs were the last big pieces. What is left needs a wheel, a probe or the flash itself |
| Does our program work with the real motor program? | Yes, in simulation: start-up, buttons, game force (EV-234) |
| Does the wheel keep pushing while an update starts? | Stock does, until the main chip restarts. Ours did too and now lets go first (EV-235) |
| Can our install change the motor's saved angles? | No. Our program never sends the message that does it, and they stayed the same in simulation (EV-234) |
| Does a trip to ours and back touch data outside the main program? | Not in simulation: only the program's own slot and the loader's note change (EV-236) |
| Who clears the loader's note? | Not stock's main program, so the loader does (EV-236). When, is number 1 |
