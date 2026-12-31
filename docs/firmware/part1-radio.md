# Base part 1 — CH58x radio (W4)

- RISC-V (QingKe) image, 0xc000 range, WCH BLE library strings
  (`CH58x_BLE_LIB_V1.80` class), 813 functions in the rv32 decompile.
- Peripheral evidence is thin: with RISC-V the base addresses are built with
  LUI/ADDI, and the decompiled text only exposes six 0x4000xxxx literals
  (0x4000c100/c200/c300/d000, 0x40000000). Address-level mapping of the CH58x
  peripherals was not attempted this pass.
- Open: BLE GATT service definition, pairing, whether/how it bridges to the
  ARM (UART? shared flash?), and whether an OTA path exists.

## UART protocol (EV-142)

- The radio (CH58x) has two UART data registers written by exactly two byte-loop
  helpers: `FUN_ram_00003a3e` -> 0x40003008 and `FUN_ram_00003bdc` -> 0x40003808
  (status regs at +3, bit 3 busy). All UART TX goes through them.
- Every message they send is 64 bytes (0x40) and starts with 0x24 (`$`) then a
  subtype byte. Builders and headers (u16 at buf[0], little-endian):
  - `FUN_ram_000053d8` 0x3124 -> bytes `24 31`, byte2 = state byte, sent on
    UART B if state(gp-0x4a3)==2, UART A if state(gp-0x4a2)==2.
  - `FUN_ram_0000542e` 0x24 + subtype 0x00/0x01/0x03 on state changes.
  - `FUN_ram_000054f0` 0x224 -> `24 02`, counter at +2, two 30-byte blocks.
  - `FUN_ram_0000556c`, `FUN_ram_0000595e` 0x3024 -> `24 30`.
- The `$`+subtype shape mirrors the ARM USART3 header family (0x124 = `24 01`,
  0x224 = `24 02`, 0xa24 = `24 0a`), making the CH58x radio a candidate for the
  USART3 peer. Not proven: the radio sends 64 bytes while the ARM's gate is
  55 (0x37) for classified frames; subtypes 0x30/0x31 are not in the ARM
  classifier; the ARM also parses the composite's 0x3680 block (VCU frame) at
  +0x21 which the radio's 64-byte layout does not obviously place there.
