# Base part 1: radio

Read from the stock program 1.92 (EV-250 to EV-255). Nothing here has been seen on a wheel. [Ours](own-radio.md) is written from this page. The functions are in
[radio.tsv](functions/radio.tsv); addresses are the ones the program runs at (it starts at `0x1000`).

## Chip

WCH CH58x (library text `CH58x_BLE_LIB_V1.8`), a RISC-V chip with Bluetooth. Fast code is copied to `0x20000000` at start.
About 137,000 of its 167,000 bytes of code are the maker's closed radio library, which we haven't read function by function.

## What it does

It is the wheel's collecting point. It gathers the rim, pedals, panel and accessories and passes them to the main chip in
one message. It also carries light colors to the rim, panel and accessories and settings to and from the phone app.

| Port | Pins | Goes to | Messages |
|---|---|---|---|
| UART1 (`0x40003400`) | PA9, PA8 | Main chip (its USART3) | the 55-byte message out, `24`, `23`, `03 21` and `67 41` in |
| UART0 (`0x40003000`), UART2 (`0x40003800`) | PB7 and PB4, PB23 and PB22 | Pedals and accessories | `23 01`, `23 11`, `24 20`, `24 99`. Which socket is which is unknown |
| UART3 (`0x40003c00`) | PB21, PB20 | Panel or a second panel plug | `80 36` |

All four run at 921,600 baud.

## The 55-byte message

**The radio builds and sends it, without being asked** (EV-250). The task at `0x66ee` puts the message together:

| Bytes | Taken from |
|---|---|
| 0–20 | Last message from the rim |
| 21–32 | Last pedals message |
| 33–42 | Last panel message |
| 43 | `0x12`, plus bit 0 while the phone app is connected |
| 44 | `2` |
| 45–54 | Two accessories, 4 bytes each, then their types |

- **When:** at once when a rim message arrives, and otherwise every 10 library ticks. A tick is usually 625 us, so 6.25 ms
  (inferred). The first one goes out 8 ticks after start.
- **Missing parts:** a part that isn't refreshed for 200 messages becomes zeros, about a second or two (inferred).
- **Something else in its place:** a phone message goes out once instead (`50` to `52`), and `82 05 77` when a rim is paired.

**Checks:** pedals need the 2-byte sum of their first 10 bytes, the panel that of its first 8. A wrong one is dropped. `23 11` and `23 01` count as pedals. A rim
`24 02` needs the 2-byte sum of its first 19; a rim `24 01` isn't checked (EV-358).

**Port 3 loses most of what it hears** (EV-361): its counter never starts over.

**Run on a simulated chip** (EV-240): `python -m openvelocity.vwheel generated/openfw stock-radio --stock FILE`. Every 5 ms with a rim,
every 6.25 ms without. The main chip's port is set to 909,090 baud, near enough to 921,600.

## Link to the rim

Not Bluetooth, but the maker's own 2.4 GHz mode (EV-251). The rim sends 16 bytes every 5 ms, and the base answers with
lights or a power-off message. Pairing uses one fixed address on 2480 MHz. After that both sides use an address made from the
rim's chip number, and the channel is that address modulo 24. With the number's bytes b0 to b3 the address is
`0x71000000 | b2 << 15 | b1 << 7 | (b0 + b3) / 2`. Speed 1 Mbit/s, Bluetooth's scrambling, check value `0x555555`; the base answers each packet with
20 bytes by itself (EV-358). The base keeps it in the first four bytes of its data flash.

## Bluetooth

Only for the phone app (EV-252). The name is `VelocityOne Race`, service `FFE0`, values `FFE1`, `FFE2` and `FFE4` of 55 bytes. The
rest (keyboard, battery, device information) is the maker's example, left in.

## Updates it passes on

`67 41 11`, `67 41 20` and `67 41 21` from the main chip are repeated to the accessory ports. That is how an accessory gets its
update through the base. No path to update the radio itself was found in this program.

## Start-up, interrupts, saved data

- **Start:** clock, four ports, radio library, Bluetooth services, rim link, a 1 kHz timer, then the task that sends the
  55-byte message.
- **Interrupts** (number): timer (16), UART0 (26), UART1 (27), slow clock (28), UART2 (33), UART3 (34), and two of the radio library.
  A program fault restarts the chip.
- **Data flash:** the rim's address at the start; the library's Bluetooth pairing data at `0x7e00`.
- **Off:** it saves nothing. The main chip tells it `24 01 01 01`, which it repeats to the rim.
