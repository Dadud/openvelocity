# Checkpoint — 2026-12-30 — W1 inter-MCU bus topology

Workstream W1 of docs/research-plan.md (autonomous scope). Static analysis only.

## Implemented

- docs/protocol/bus-topology.md: per-image serial peripheral inventory, named
  links, open partners, and the decompile-gap table.
- Evidence EV-119 (bus inventory + links) and EV-120 (vector/stub gap).

## Verified

- ARM UART4 = Wi-Fi module (AT+GMR / WIFI CONNECTED, FUN_0801e04c TX,
  FUN_0801e158 parser).
- ARM USART2 = DMA stream driver; callback 0x080109d8 (recovered by hand
  disassembly) handles the 0xAA-01 handshake (len>=8, buf[4]==0) and a 9-byte
  83-19-99 message with a 16-bit value; default FUN_08025718.
- ARM USART1 = 0x124/0x125/0x123 protocol cluster (FUN_0801aba8/0801ae76/08019dd2).
- part 3 USART2 TX via DMA1 ch7 (EV-116); part 3 has a USB driver (FUN_080157e0).
- Vector-table stubs are largely absent from the pseudocode (EV-120).

## Remaining open (recorded, not guessed)

- ARM USART1 0x124/0x125 partner device; writer of struct byte 0x2000a2cf;
  ARM USART2 peer vs part-3 10-byte frame (no parser match found);
  part-2 import base (vector table at 0x08006000).

## Next

- W2: build path and flash layout.
