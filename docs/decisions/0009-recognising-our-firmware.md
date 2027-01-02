# Decision 0009: how the app recognises our firmware, and our USB number

Date: 2026-12-31 · Status: recognition built, in simulation only. **The owner chose to
apply for a USB number only when a release is near.** Until then we keep the test number

## Context

The app may only change settings on a wheel that runs our firmware (decision 0007). A wheel with stock must never
get one of our messages, not even a question. (Since 0.1.4 the owner's test build shows stock's number: [decision 0018](0018-the-stock-usb-number.md).) Our test number, `1209:0001`, is no proof: anyone may use it for
experiments.

## Recognising the wheel

1. **Look, don't ask.** The app compares what every USB device shows when it is plugged in: number, joystick, and
   the lengths of its longest reports. Turtle Beach's number `10F5` always ends the search, whatever else fits.
2. **Ask who it is.** Only then does it read feature report `0x50`, which our firmware answers and never accepts:

| Byte | Meaning | Now |
|---|---|---|
| 0 | Report number | `0x50` |
| 1–12 | `OpenVelocity` | fixed |
| 13 | Format of this report | 1 |
| 14 | Hardware: 1 is the Race's main chip | 1 |
| 15–17 | Our version | 0.1.0 |
| 18 | 1 for a test build, whose USB number isn't ours | 1 |
| 19 | Settings format (decision 0007) | 2 |
| 20–21 | The stock version it was compared with | `0x0192` |
| 22–32 | Spare; the app ignores them | 0 |

3. **Everything must fit.** Name, format, hardware, settings format, and the same version here as in the USB release
   number. If the settings formats differ, the app says which side to update and writes nothing.
4. **Again before every save.** The wheel may have been swapped while the page was open.

The firmware's side is `openfw/main/identity.h`, the app's is `openvelocity.identity`.

For a real wheel the app does step 1 only. It can then name our firmware and show live controls. Steps 2 to 4 have no
connection to a real wheel; adding one needs an approved entry under decision 0003 and its safety review.

**Not solved:** in update mode the wheel runs Turtle Beach's loader and shows its number (`10F5:7078`), so nobody can tell from
USB which program is installed. The installer's note covers that.

## The USB number

Checked on 2026-12-31. A release may not use `1209:0001`, nor stock's number.

| Option | Cost | Fits us? |
|---|---|---|
| **[pid.codes](https://pid.codes/howto/), `1209:4F56`** (recommended) | Free | Needs public source and a recognised licence, both of which we have. For a firmware-only project they may ask why we need one. [OpenFFBoard](https://github.com/pidcodes/pidcodes.github.com/blob/master/1209/FFB0/index.md) has its number there. `4F56` ("OV") had no entry |
| [Openmoko's registry](https://github.com/openmoko/openmoko-usb-oui) | Free | Second choice. Says outright that open firmware is enough, but wants copyright and licence lines in every source file |
| [Own vendor number](https://www.usb.org/node/1809) | US$6,000 | Not worth it |
| Keep Turtle Beach's `10F5:7077` | None | No. It isn't ours to use, and neither our app nor the stock Tuner could tell the two programs apart |

pid.codes and Openmoko share out numbers the USB organisation (USB-IF) doesn't support sharing. pid.codes says its number dates from before
that was forbidden. Another applicant reports that pid.codes answers in batches, weeks apart, so apply well before a release.

**Done on 2027-01-01:** the scope note under the licence in `LICENSE` kept GitHub from recognising it as MIT. It moved to the README. The plan was: move the
note to the README, so a reviewer sees a plain licence.

**The request**, as two new files in pid.codes' repository:

```text
org/openvelocity/index.md
---
layout: org
title: OpenVelocity
site: https://github.com/Dadud/openvelocity
---
Open firmware and tools for the VelocityOne Race racing wheel. Not affiliated with Turtle Beach.

1209/4F56/index.md
---
layout: pid
title: OpenVelocity wheel
owner: openvelocity
license: MIT
site: https://github.com/Dadud/openvelocity
source: https://github.com/Dadud/openvelocity/tree/main/openfw
---
Open firmware, written from scratch, for the main chip of an existing force feedback wheel. It needs its own number
so that computers and our app never mistake it for the original firmware.
```

**Once granted:** change `USB_PRODUCT` in `openfw/main/identity.h`, the product name in `usb.c`, and add the number to `USB_IDS` in
`identity.py`. The test-build mark goes away by itself. Linux applies its
[wheel driver](https://github.com/torvalds/linux/blob/master/drivers/hid/hid-universal-pidff.c) by number, and the stock wheel is on
that list, so ask for ours to be added too.
