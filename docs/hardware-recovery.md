# Hardware inside the Race and recovery routes

Researched 2026-12-30 from the public FCC filing **XGB-231028WH** (VelocityOne
RACE; Bureau Veritas report ref 2311WDG0023-2, "Photographs of the EUT",
exhibit Internal-Photos-7082499, 10 pages) and from the firmware binaries
already analysed in this repo. No vendor files are copied here; photo-visible
board legends are transcribed.

## Chip and board inventory

### From the FCC internal photos

| Photo page | Board / assembly | Visible parts and legends |
|---|---|---|
| 1–2 | Opened base (bottom cover, chassis, motor) | KDRIVE / KINETIC DRIVE motor unit; motor bracket; harnesses |
| 3 | Touch sub-board | Three touch electrodes `Menu`, `Select`, `View`; connector `GND VCC SDA SCL INT` (I²C) |
| 4 | Small interface board | long FPC connector, electrolytic cap, round transducer, small connector |
| 5 | Pogo-pin PCB `2201-2-2024` | `Pogo Pin PCB`, `DC12V input`, `5V`, `LED`, `GND`; concentric pogo contact field on the back |
| 6 | Small board `HB-13000-U182-AY` | `Turtle Beach 1026`, `A1 2022.09.02`, one tactile switch, small connector |
| 7 | Narrow board | one black IC-like package (unreadable), crystal-like can, two USB-C-shaped receptacles |
| 8 | **Main PCB `XONE-TRSS001-Main-AY-4`** (`A4 2023-10-10`) | Motor terminations `红/蓝/黑/黄` = `U/V/W/G`; headers `J20/LCD`, `XONE Button`, `L_Center`, `R_Center`, `GND/+5V`; inductor `101`. Reverse side: two large QFP/QFN packages (main + secondary controller), four–five DPAK power FETs, two `330` inductors, shunt `R010`, two big electrolytics, a printed/depopulated antenna pattern, three USB-C receptacles, DC barrel jack |
| 9 | Display module | ~5.5" class TFT-LCD, orange FPC with one large driver/controller IC (marking unreadable), `RoHS` + `DISPLAY…` silkscreen |
| 10 | **Controller board `146666G_Y2065`** | QFN-56-class `U2` with 12 MHz crystal `Y2`; **test pads `BOOT`, `DIO`, `CK`, `RX`, `TX`**; unpopulated 4-hole header `3.3V / D+ / D− / GND`; USB-C receptacle. Layout is strongly **RP2040-class** (BOOT strap + SWD `DIO/CK` + 12 MHz + USB) — the chip's laser marking itself is not legible at the filing's 991×743 photo resolution, so the part is **inferred, not read**. |

Board attribution of page 10 is not labelled in the photos; it is a secondary
controller board (its MCU is not one of the four ROM images in the update
file). The main MCU marking on `XONE-TRSS001` is likewise unreadable at photo
resolution.

### From the firmware binaries (already established)

| Update tag | Image | MCU family (inferred from peripherals/libraries) | Recovery family |
|---|---|---|---|
| `0xc0` | Base part 1 `[0x00000,0x2c000)` | **WCH CH58x** BLE radio (RISC-V QingKe; `CH58x_BLE_LIB_V1.80`) | WCH ISP over USB / WCH-Link |
| `0xa0` | Base part 2 `[0x2c000,0x39000)` | Not STM32F1: Cortex-M4F with four ADCs, likely Nations N32G455 (EV-158) — motor controller | SWD (ST-Link/CMSIS-DAP) or USART1 bootloader |
| `0xb0` | Base part 3 `[0x39000,0x42000)` | STM32F1-class (GPIOB scan, TIM2 encoder, own USB peripheral) — panel/controls | SWD or USART1 bootloader |
| `0x80` | Base part 4 `[0x48000,end)` | STM32F1-class — main USB MCU (PID 7077 composite, updater state machine) | SWD or USART1 bootloader |
| (skipped) | `[0x42000,0x48000)` | Pedals-family image embedded in the base file (not sent by the updater) | same as STM32F1-class |
| rim file | `VelocityOneTuner_Wheel_Firmware.bin` | **WCH CH32V20x** (RISC-V; `CH32V20x_BLE_LIB_V1.1`) | WCH-Link or USART1 ISP |

"STM32F1-class" is from peripheral addresses (GPIO 0x40010800, RCC 0x40021000,
USB 0x40005c00); a GD32F103 pin-compatible clone cannot be distinguished from
the binary alone. Some MCU markings in the photos may carry the vendor; not
readable at filing resolution.

## If it bricks: recovery routes

Ranked by what the evidence supports. Everything here is **research only** —
the project's no-write posture stays until a bench plan is agreed.

1. **The wheel's own loader (no tools).** The loader is separate from the main
   program, and an update never writes it (EV-148, EV-151). It shows up as PID
   7078/7093, and the stock Tuner can then rewrite all four chips. An update
   that stops halfway probably leaves the wheel in the loader (inferred from
   the pedals loader, EV-152). The gap: a program that was written completely
   but crashes at start-up. Then only a start-up button combination would get
   back in. The loader reads Menu and View at start-up, which suggests one
   exists (inferred, EV-151). **Try this on a spare wheel first.**
2. **SWD via the debug pads (STM32F1-class MCUs).** The photo-visible
   `DIO/CK` (SWDIO/SWCLK) pads prove debug pads exist on the `146666G_Y2065`
   board; the `XONE-TRSS001` main board's SWD pads were **not identified** in
   the photos (may be absent or hidden under parts). If exposed:
   - ST-Link V2 clone / ST-Link V3 / CMSIS-DAP + OpenOCD or
     STM32CubeProgrammer; wire `SWDIO`, `SWCLK`, `GND`, `NRST` (reset).
   - **Connect under reset** to reach a wedged MCU; read out all flash first
     (full backup) before any write.
   - RDP level 1 requires a full-chip erase to unlock; that wipes the MCU (no
     readback) but restores flashability with a known-good image.
3. **USART1 system bootloader (STM32F1-class).** Pull `BOOT0` high, power up,
   flash over USART1 (e.g. `stm32flash` / CubeProgrammer) — needs access to
   BOOT0 and TX/RX pins. The `RX/TX` pads on the page-10 board are the sort of
   test pads this uses; on the main board the equivalent pins would have to be
   located.
4. **WCH MCUs (CH58x radio, CH32V20x rim).** WCH's own tools:
   - CH58x: WCHISP (USB, bootloader in ROM; pull the ISP pin per the CH58x
     datasheet) or WCH-Link two-wire debug.
   - CH32V20x: WCH-LinkE/WCH-Link, or USART1 ISP with BOOT0.
   - "Drag" flashing: WCHISP flashes a file dropped into its window; the
     CH58x/CH32V boot ROM enumerates as a USB device in ISP mode.
5. **RP2040-class board (if confirmed).** Hold `BOOT` (or short the BOOT pad)
   while plugging USB → RPI-RP2 mass-storage device → drag a `.uf2`. Also
   SWD via `DIO/CK` with a picoprobe/Debug Probe. This is the literal
   drag-and-drop path if the chip is an RP2040.
6. **SPI/eMMC readers** (CH341A etc.) are fallbacks only if the chips are
   socketed/accessible; not a plan for soldered QFN/QFP parts.

## What this means for the spare-wheel question

- A second wheel is still the only way to test the base's own update flow
  without risking the daily driver, because no debug pads were found on the
  main board photos and none of the recovery routes are verified on real
  Race hardware yet.
- Recovery routes materially improve the odds: the controller board exposes
  BOOT/SWD pads and the archive's chip families all have standard
  vendor-tool paths. Before any custom-flash attempt, the conservative order
  is: confirm the main board's debug points with an open unit, take a full
  flash backup via SWD (or via the stock updater if it dumps), then test.

## Sources

- FCC filing XGB-231028WH (Voyetra Turtle Beach, Inc.) — internal photos
  exhibit (Bureau Veritas Shenzhen ref 2311WDG0023-2), pages 1–10. Mirrored
  at research.ib-lenhardt.com/fcc/id/XGB-231028WH.
- Repo evidence: EV-064/065 (ARM container), EV-095/096 (part 2/3 MCUs),
  EV-148/149 (update commands, replacing EV-110), EV-109 (boot handler), EV-111 (gate arming).
