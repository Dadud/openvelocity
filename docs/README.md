# Documentation

Start with the group that fits you. Front page: [README](../README.md). Questions: [Discord](https://discord.gg/HzmYvY5Q6f).

## I have a VelocityOne Race

| Page | What it tells you |
|---|---|
| [Status](STATUS.md) | Where the project stands |
| [Every chip](every-chip.md) | Which parts of the wheel have a program of ours |
| [Motor review](motor-review.md) | What a qualified reviewer needs before our motor program may drive a real motor |
| [v1 target](v1-target.md) | What the first release will do |
| [Using the tools](using-the-tools.md) | What you can run today |
| [Getting back to the original firmware](recovery.md) | What is known to work, and what isn't |
| [Install guide](install-guide.md) | **On hold, and for the owner's wheel only** |

## I want to help

| Page | What it tells you |
|---|---|
| [Contributing](../CONTRIBUTING.md) | Setup, claiming work, pull requests |
| [Safety](safety.md) | What is forbidden, and what would lift it |
| [Backlog](backlog.md) | The only task list |
| [Code map](code-map.md) | Where each part of the code lives |
| [Roadmap](../ROADMAP.md) | The whole goal |

## I want to know how the wheel works

| Page | What it tells you |
|---|---|
| [Architecture](architecture.md) | The chips and how they talk; each part in the [hardware matrix](hardware-matrix.md) |
| Chip by chip | [Main](firmware/part4-main.md), [motor](firmware/part2-motor.md), [radio](firmware/part1-radio.md), [control panel](firmware/part3-panel.md), [rim](firmware/rim.md), [pedals](firmware/pedals.md), [shifter](firmware/shifter.md) |
| [Every function](firmware/functions/README.md) | The original programs, function by function, in our own words |
| [Versions compared](firmware/variants.md) | How the original versions differ |
| Messages | [USB reports](protocol/tuner-report-layouts.md), [updates](protocol/firmware-update.md), [between the chips](protocol/bus-topology.md), [radio link](protocol/usart3-frames.md) and its [receiver](protocol/usart3-rx-handler.md), [display link](protocol/usart2-bridge.md), [base program's USB commands](protocol/arm-semantics.md) |
| Screen | [Variables](display/vp-map.md), [pages and early firmware analysis](wheel-ui-analysis.md) |
| [The maker's app](tuner-app-map.md) | How it is put together |
| [Update files](firmware-map.md) | What is in each one |

## I want to know how ours works

| Page | What it tells you |
|---|---|
| [Plan](open-firmware-plan.md) and [rules](../openfw/RULES.md) | What ours replaces, and what it must always do |
| Our programs | [Radio](firmware/own-radio.md), [rim](firmware/own-rim.md), [pedals](firmware/own-pedals.md), [motor](firmware/own-motor.md) (simulation only); main and panel in the [source folder](../openfw/README.md) |
| [Release](release.md) | What the first public release still needs, and who does it |
| [Firmware package](firmware-package.md) | What is in our one file |
| [Fidelity](simulation/fidelity.md) | How close the virtual wheel is to the real one |
| [Methods](methods.md) and [build notes](firmware-build.md) | How we work things out and build |
| [Related work](related-work.md) | Other projects, credits and licenses |

## Before a first install

[What is still unknown](first-flash.md), [hardware recovery](hardware-recovery.md), [backup plan](backup-plan.md) and the
[capture plan](protocol/capture-plan.md) ([without a reboot on Windows](protocol/windows-no-reboot.md)).

## Records

[Decisions](decisions/) say why, [checkpoints](checkpoints/README.md) say what happened when, [audits](audit/2026-12-31-contradictions.md)
say what didn't add up. Closed plans are in [history](history/README.md).

---

# For people who edit these pages

Each kind of fact has one home. Other pages link to it instead of repeating it. If two pages
disagree, the one listed here wins; fix the other. `tests/test_docs.py` checks the links, and that every page is listed above.

| Kind of fact | Home |
|---|---|
| Goal and release | [ROADMAP](../ROADMAP.md), [v1 target](v1-target.md) (approved by the owner) |
| Current state | [STATUS](STATUS.md); per chip in [every chip](every-chip.md) |
| What to do next | [Backlog](backlog.md) |
| What is forbidden | [Safety](safety.md) |
| What we know, and from where | [Evidence register](evidence.tsv), append only |
| What we assume, and what falls with it | [Assumptions](assumptions.md) |
| What we used to believe | [Superseded](superseded.md) |
| What a stock program does | Its page in [firmware/](firmware/) |
| What is said on USB and between chips | [protocol/](protocol/); the main chip's links in [part 4](firmware/part4-main.md) |
| What our firmware must always do | [openfw/RULES](../openfw/RULES.md) |
| How faithful the simulation is | [Fidelity](simulation/fidelity.md) |

## What depends on what

```text
evidence -> assumptions -> chip pages -> simulation -> results -> decisions -> firmware and app
                                 \-> safety and recovery gates -----------------^
```

A change on the left means checking everything to its right. The "rests on it" columns in
[assumptions](assumptions.md) say where.

## Words we use

| Word | Means |
|---|---|
| **observed** | Seen on a real wheel, or stated by the owner |
| **verified** | Anyone can repeat it. Say how: *static* (read in a file) or *in simulation* |
| **inferred** | Our interpretation. Could be wrong |
| **unknown** | Nobody knows. Better than a guess |

Results of a simulated run are PASS, FAIL, INCONCLUSIVE (depends on something unknown), UNSUPPORTED (needs
hardware we don't model) or BLOCKED (needs something that isn't here).
