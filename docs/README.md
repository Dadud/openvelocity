# Which document holds what

Each kind of fact has one home. Other pages link to it instead of repeating it. If two pages
disagree, the one listed here wins; fix the other.

| Question | Home |
|---|---|
| What are we trying to do, and what ships? | [ROADMAP](../ROADMAP.md), [v1 target](v1-target.md) (approved by the owner) |
| Where do things stand? | [STATUS](STATUS.md) |
| What should be done next? | [Backlog](backlog.md), the only task list |
| What is forbidden, and what would lift it? | [Safety](safety.md) |
| What do we know, and from where? | [Evidence register](evidence.tsv), append only |
| What do we assume, and what falls with it? | [Assumptions](assumptions.md) |
| What did we use to believe? | [Superseded](superseded.md), [audits](audit/2026-12-31-contradictions.md) |
| Which chips and links does the wheel have? | [Architecture](architecture.md); the [hardware matrix](hardware-matrix.md) for each part |
| What does each stock program do? | [firmware/](firmware/), one page per chip; [every function](firmware/functions/README.md) |
| How do versions differ? | [Versions compared](firmware/variants.md) |
| What is said on USB and between chips? | [protocol/](protocol/), [part 4](firmware/part4-main.md) for the main chip's links |
| How does an update work, and what if it fails? | [Update sequence](protocol/firmware-update.md) |
| How do we get back to stock? | [Recovery](recovery.md); tools and pads in [hardware recovery](hardware-recovery.md); reading the chips out in the [backup plan](backup-plan.md) |
| What is unknown before the first flash? | [First flash](first-flash.md) |
| What is in our one firmware file? | [Firmware package](firmware-package.md) |
| Which chips run our program? | [Every chip](every-chip.md) |
| What must our firmware always do? | [openfw/RULES](../openfw/RULES.md) |
| How close is the simulation to the wheel? | [Fidelity](simulation/fidelity.md) |
| Why was it done this way? | [decisions/](decisions/) |
| What happened when? | [checkpoints/](checkpoints/README.md) |

[The research plan](research-plan.md), [research roadmap](VelocityOne_Race_Roadmap.md) and [handoff notes](HANDOFF-notes.md)
are history. The research roadmap's gates still apply.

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
