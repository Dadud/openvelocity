# Research completion plan — autonomous scope

> **Closed, kept as history.** Open items moved to the [backlog](../backlog.md). Later evidence settled some rows below: 0x125 on USART1
> is the motor chip (EV-161), USART2 is the display (EV-170), and the Wi-Fi port is unknown again (U-05).

**Plan status (2026-12-30): W1–W7 executed and closed. See the closure table
for verified / open / needs-owner per question. Open items are real open
questions, not assumed answers.**

Owner-directed (2026-12-30). Everything below is work that needs **no hardware
access and no owner input**. Each workstream ends in evidence rows, a checkpoint
file, updated STATUS, a passing test suite and a pushed commit with green CI.

## Rules

- Static analysis only: the archive at `D:/Projects/velocityone-firmware/`, the
  decompiles under `generated/`, and public documentation. No device access, no
  writes, no flashing, no external posts (issues, PRs, comments).
- Anything that cannot be closed statically goes into the closure table as
  `needs owner` — never guessed.
- Evidence IDs continue from the highest row in `docs/evidence.tsv` and are
  append-only. One checkpoint file per workstream, listed in the README index.
- Licences: cite every third-party project used (see `docs/related-work.md`).
  No GPL/LGPL code copied or linked.

## Workstreams, in priority order

### W1 — Inter-MCU topology and the button-name join

- Bus map for every image (base parts 1–4, rim, pedals, shifter): enumerate
  USART/SPI/I2C/USB peripherals from literal pools, trace init and TX/RX
  functions, and name both endpoints of every link that exists in the Race.
- Close the two named gaps: which device speaks the 0x124/0x125 USART1 family;
  who writes the struct byte at 0x2000a2cf; and whether the part-3 10-byte
  frame bits can be matched to button names (T1–T5, B1–B4, D1–D3, power,
  K-Drive) using the arm-side consumers plus the owner-session report bits
  (EV-079–082).
- Deliverable: `docs/protocol/bus-topology.md`, updated pin table.
- Done when: every link is either named at both ends with evidence, or marked
  unknown with the pool-address evidence collected.

### W2 — Build path and flash layout (custom-firmware feasibility)

- Per image: memory map (vector table, .data/.bss init, flash page size, free
  space), usable hook areas.
- STM32F1-class parts: stand up an arm-none-eabi build path for one part
  (prefer part 4 then part 3); attempt to rebuild a stock part; record toolchain
  differences if byte-identical is not reachable, otherwise produce a rebuild
  harness and its diff report.
- WCH images (part 1, rim): assess ch32fun/minichlink (MIT) as the build/flash
  path; note licence boundaries.
- Deliverable: `docs/firmware-build.md` (+ scripts if needed).
- Done when: a stock part rebuilds to a comparable binary with the diff
  documented, or a specific blocker is recorded with evidence.

### W3 — Main ARM semantics (part 4), remaining subsystems

- Status/heartbeat builder (`67 81 01`), settings and profile persistence
  (does the ARM write flash/EEPROM on its own, where), remaining dispatcher
  command IDs, USB class layer and the feature reports 05/06/07, the
  `FUN_08012568` VP-writer map (VP addresses and meanings), and the power
  button / menu logic (hook points for the owner's two firmware requests:
  SELECT latch, power button behaviour).
- Deliverable: `docs/protocol/arm-semantics.md`, part-4 function map.
- Done when: each area is described with function names and evidence IDs, or
  listed in the closure table as open.

### W4 — Other images' semantics (part 2, part 1, rim, pedals, shifter)

- Part 2 (motor MCU): control architecture (timers/PWM, ADC sampling,
  protections) and its link to part 4 — descriptive only.
- Rim (CH32V20x): input pipeline (paddles, buttons, sampling), link protocol
  to the base.
- Pedals and shifter: sampling/calibration and their USB roles (separate USB
  devices; already partially listed in the Tuner PID table).
- Part 1 (CH58x radio): BLE service and its link to the ARM.
- Deliverable: `docs/firmware/<image>.md` per image.
- Done when: each image has a function map with verified roles or an explicit
  open list.

### W5 — Variant coverage

- Decompile the embedded 24 KB pedals-family image in the base file's skipped
  range (seed: import base 0x08010000, SP 0x20006458, reset 0x08010305) and
  identify its role.
- PS5 base / rim / shifter: diff against the PC/Xbox builds, locate changed
  functions, summarise the functional differences.
- KD3 images: out of scope (different product, not owned); state once.
- Deliverable: `docs/firmware/variants.md` + EV rows.

### W6 — Tuner app remaining flows

- Map the app's non-command logic: which UI actions call which command method,
  the update flow's order and waits, what replies/statuses it reads, feature
  report use, version display sources.
- Deliverable: `docs/tuner-app-map.md` (offline IL reading, same method as
  `tools/tuner-il/`).
- Done when: every command the app can send has a caller and a UI trigger
  recorded, or is listed open.

### W7 — Display / VP map and menu paths

- Enumerate `FUN_08012568` call sites into a VP usage table; join it to the
  DGUS catalog (pages, VPs, controls); reconstruct the on-wheel menu page
  switches where static evidence allows; cross-check show-file semantics
  against public DGUS documentation (reading only).
- Deliverable: `docs/display/vp-map.md` + EV rows.

## Closure table (definition of "research phase done")

At the end of W1–W7 every question below is `verified` (with EV ID),
`inferred` (with the reason), or `needs owner/hardware`:

| # | Question | Now | Target |
|---|---|---|---|
| 1 | What links which MCU to which (full bus map)? | verified in part (EV-119, EV-130): ARM UART4=Wi-Fi; USART3 = stacked 0x124/0x123/0x3680 frame parser (DMA ch2/3), 0x3680 block = part-3 panel frame (EV-139); USART1=0x125 family (ch4/5); USART2=shared downstream queue + DMA callback (ch6/7; EV-132); part3 USART2 TX frame — receiver still unresolved |
| 2 | Pin ↔ button-name table for the panel | live press session (EV-138) confirms T1..T4 = report byte18 bits4..7 (148..151), T5..B3 = byte19 bits0..3 (152..155), B4 = bit4 (156); combined with EV-131 names close on the ARM side; pins verified (EV-107); 0x3680-block=part-3-frame link PROVEN via .data-initialised header (EV-139): PB14=T1, PB4=T2, PB5=T3, PB6=T4, PB7=T5, PB13=B1, PB8=B2, PA15=B3; frame[3] bits and B4 pin remain open |
| 3 | Which device speaks 0x124/0x125? | USART3 normal frame = 55 B composite (0x124@+0, 0x123@+0x15, VCU 0x3680@+0x21, tail; EV-140/141) from an unknown aggregator — part 3 is not the peer (EV-141); CH58x radio = candidate ($+subtype 64-byte frames, EV-142); 0x125 USART1 family open |
| 4 | Can a stock image be rebuilt with an open toolchain? | verified no-go offline (EV-121); arm-none-eabi-gcc 16.2 patch path works |
| 5 | Flash layout, free space, hook areas | verified (EV-121): bases, SP/reset/vectors, FF free space (p3 9.3 KB, pedals 17 KB, p4 644 B) |
| 6 | ARM heartbeat/settings-persistence/feature reports | partial (EV-123/124/125): flash API + write sites, dispatcher IDs, register writer; heartbeat + feature reports open |
| 7 | Display VP map and menu flows | partial (EV-129): 59 pages/1250 controls/524 VPs, 0x24 bridge; page↔VP semantics + menu state machine open |
| 8 | Power button path and hook points | open (EV-124/125 partial only) |
| 9 | Motor MCU control architecture | partial (EV-126): TIM1/TIM8/TIM4 + RCC owners; semantics open |
| 10 | Rim input pipeline and link | partial (EV-126 + wheel-ui-analysis: RIM TIM3/TIM4 counters, ADC1 DMA, GPIOC input selector); link open |
| 11 | Pedals/shifter/radio semantics | partial (EV-126): ADC/timer owners, radio literals; semantics open |
| 12 | Embedded 24 KB image, PS5 diffs | verified (EV-127): embedded = pedals-family; PS5 = separate builds; pedals identical |
| 13 | Tuner app UI↔command map | verified callers (EV-128); feature-report use not found |
| 14 | Device-side authentication / image checks (EV-104) | unknown — needs owner/live |
| 15 | Live reply/ACK semantics (Gate 2) | needs owner capture (Gate 2) |
| 16 | Bootloader/PID-7078 enumeration, power-on boot entry | needs hardware/owner (not reachable statically this pass) |
| 17 | Hardware: MCU markings, main-board debug points, recovery test | needs owner/hardware |

## Owner-gated — do not attempt under this plan

Live capture (T4), any hardware write/flash/recovery test (T5, T6, Gate 2),
opening the unit, external posts (issues/PRs/comments), and any question that
needs the owner's judgement.
