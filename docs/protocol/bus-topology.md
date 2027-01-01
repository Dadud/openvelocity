# Inter-MCU bus topology (W1)

> **History.** The [architecture](../architecture.md) page has the current picture. Corrections: USART1's other end is the motor chip
> (EV-161, EV-162) and USART2's is the display (EV-170). The Wi-Fi row below names the right port, UART4,
> with USART2's address (EV-254). USART3's other end is the radio (EV-250).

Working draft from the first static pass. Method: literal-pool scan of each image
for serial-peripheral bases (± offset), map pool address → `DAT_` references →
owning function in the pseudocode; then match protocol shapes between senders
and receivers. Everything here is static.

## Peripheral inventory per image

Pool words resolving to peripheral bases (counts = number of pool words):

| Image | USART1 | USART2 | USART3 | UART4 | UART5 | SPI1 | SPI2 | SPI3 | I2C1 | USB |
|---|---|---|---|---|---|---|---|---|---|---|
| ARM (part 4) | 6 | 3 (+DR) | 6 | 4 | 16 | 2 | 5 | 5 | 6 | 8 |
| part 2 | 1 | — | — | 3 | 3 | — | 2 | — | — | — |
| part 3 | 1 | 1 (+DR) | 2 | 1 | 9 | — | — | — | — | 1 |
| pedals | 5 | 1 | 2 (+DR) | 1 | 25 | — | — | — | — | 2 |
| shifter | 1 (+DR) | 1 | 1 | 1 | 8 | — | — | — | — | 1 |

Notes: the "UART5" pool counts are large in every image, and most of those pools
are not referenced by any decompiled function, i.e. they sit in code Ghidra did
not turn into functions (see the vector-table gap below). Counts include words
inside un-decompiled code, so treat them as "the peripheral is referenced in the
image", not as a call count.

## Links with a named endpoint

| Link | Evidence |
|---|---|
| ARM UART4 ↔ Wi-Fi module (AT command link) | `FUN_0801e04c` sends via 0x40004400+4; `FUN_0801e158` sends `AT+GMR`, waits for `WIFI CONNECTED`; string literals at 0x0801e24b/0x0801e25c |
| ARM USB ↔ PC host | report descriptors found in the image (PID 7077), dispatcher `FUN_0801badc` |
| part 3 → USART2 TX, DMA1 channel 7 | `FUN_08013b48` writes to 0x40004404, sets DMA1 channel 7 (`0x40020080`+); drains the message queue built by `FUN_08013cc4` (the 10-byte panel frame, EV-116/EV-107) |

## Links with one unknown endpoint

| Link | What is known | Candidate |
|---|---|---|
| ARM **USART2** (DMA byte stream, RX callback at 0x080109d8) | RX/TX via DMA; callback checks state==5 and update-flag clear, matches an 8-byte message with buf[4]==0, buf[5]==0xAA, buf[6]==1 (copies to 0x20000024 area), and a 9-byte message with buf[3..5] = 83 19 99 carrying a 16-bit value from buf[7..8]; default handler `FUN_08025718` | could be the VCU/panel (part 3) — but the part-3 10-byte frame (bytes 2–3 = button bits, 4–6 = dial deltas, 8–9 = sum) does **not** match any branch seen; open |
| ARM **USART1** (0x124/0x125/0x123 30-byte protocol cluster, `FUN_0801aba8`, `FUN_0801ae76`, `FUN_08019dd2`) | `FUN_0801ae76` stores 30-byte 0x125 frames; the report builder reads T/B bits from payload byte 8 (0x2000a46c) and byte 9 (B4) | sender not built by part 3 in the code inspected and not in the rim; open (part 1 / part 2 / part 3 via another port?) |
| part 3 **USART2** TX → | 10-byte panel frame, 10 Hz-ish queue; two ISR-dispatched timer chains exist (TIM2/TIM4/5/6/7 vectors) | unknown receiver; the ARM's USART2 callback does not parse it |

## Sender-side facts proven in W1

- The ARM USART2 driver (`FUN_0801e26c` RX DMA 254-byte buffer, `FUN_0801e2e6`
  TX DMA, `FUN_0801e3e8` copy, `FUN_0801e572` callback trampoline) is a generic
  framed-stream driver: the callback IS the parser. Callback pointer is taken
  from 0x0801099c → 0x080109d8 (decompiled by hand; Ghidra missed it).
- The `+0x23` byte the report builder reads (0x2000a2cf) is written via pointers
  held in `iVar`-style locals, which the decompiler does not resolve back to the
  struct; the known direct writers (`FUN_0801d12e`, `FUN_0801badc`) write a
  *different* struct at 0x20000894 / 0x2000c630. Which function writes
  0x2000a2ac+0x23 is still open.
- `FUN_0801d12e` is a large periodic task (18 KB pseudocode, called from
  `FUN_08014be4`) that copies bitfields between structs 0x2000a2ac and
  0x20000894; it may be the aggregation step that feeds the report builder and
  is the best lead for the pin↔name join.

## Decompile gap: vector-table handlers are not in the pseudocode

Reading each image's vector table (words 16..) and comparing with the function
list in `pseudocode.c`:

| Image | Handlers pointed to | Missing from pseudocode |
|---|---|---|
| ARM (part 4) | 16 | 7 |
| part 3 | 15 | 11 (incl. TIM2/TIM4/TIM5/TIM6/TIM7, EXTI0–4, EXTI9_5, EXTI15_10, USB LP) |
| pedals | 4 | 4 |
| shifter | 8 | 4 |
| part 2 | 0 in 0x08010000+ (its vector table is linked at 0x08006000) | — (import base needs confirmation) |

The missing ones are small stubs (checked TIM2/TIM4/TIM5: `push {lr}; check flag;
clear; ldr r0,[rw]; ldr r0,[r0]; blx r0` — they call a registered callback
pointer). So the pseudocode covers all large functions but not the ISR stubs;
the ISR → callback map has to be recovered by hand (Capstone) when needed.

## Open (handed to later workstreams)

- 0x124/0x125 partner and the struct-0x2000a2cf writer (W1 remainder).
- part-2 import base check (W2).
- USART2 peer on the ARM and the part-3 USART2 receiver (W1/W4).
