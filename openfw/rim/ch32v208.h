/* The registers of WCH's CH32V208 that our rim program uses. From WCH's public data sheet and headers. */
#ifndef OV_CH32V208_H
#define OV_CH32V208_H

#include "types.h"

/* Clocks */
#define RCC_CTLR R32(0x40021000)
#define RCC_CFGR0 R32(0x40021004)
#define RCC_AHB R32(0x40021014)
#define RCC_APB2 R32(0x40021018)
#define RCC_APB1 R32(0x4002101C)
#define RCC_REASON R32(0x40021024) /* bits 28 and 29: restarted by the program or its watchdog. Bit 24 forgets them */

/* Pins. Port 0 is A. */
#define PORT(p) (0x40010800 + 0x400 * (p))
#define PIN_SETUP(p, n) R32(PORT(p) + 4 * ((n) >> 3))
#define PIN_READ(p) R32(PORT(p) + 8)
#define PIN_ON(p) R32(PORT(p) + 16)
#define PIN_OFF(p) R32(PORT(p) + 20)

/* Timer 2 to 4 */
#define TIMER(n) (0x40000000 + 0x400 * ((n) - 2))
#define TIM_CTLR1(n) R32(TIMER(n))
#define TIM_SMCFGR(n) R32(TIMER(n) + 0x08)
#define TIM_DMA(n) R32(TIMER(n) + 0x0C)
#define TIM_LOAD(n) R32(TIMER(n) + 0x14)
#define TIM_CHCTLR1(n) R32(TIMER(n) + 0x18)
#define TIM_CHCTLR2(n) R32(TIMER(n) + 0x1C)
#define TIM_CCER(n) R32(TIMER(n) + 0x20)
#define TIM_COUNT(n) R32(TIMER(n) + 0x24)
#define TIM_PRESCALE(n) R32(TIMER(n) + 0x28)
#define TIM_RELOAD(n) R32(TIMER(n) + 0x2C)
#define TIM_WIDTH4(n) R32(TIMER(n) + 0x40)

/* Converter 1 */
#define ADC_CTLR1 R32(0x40012404)
#define ADC_CTLR2 R32(0x40012408)
#define ADC_SAMPLE1 R32(0x4001240C)
#define ADC_SAMPLE2 R32(0x40012410)
#define ADC_LIST1 R32(0x4001242C)
#define ADC_LIST3 R32(0x40012434)
#define ADC_DATA 0x4001244Cu

/* DMA 1, channels from 1 */
#define DMA_CONTROL(n) R32(0x40020008 + 20 * ((n) - 1))
#define DMA_COUNT(n) R32(0x4002000C + 20 * ((n) - 1))
#define DMA_PART(n) R32(0x40020010 + 20 * ((n) - 1))
#define DMA_MEMORY(n) R32(0x40020014 + 20 * ((n) - 1))

/* Flash */
#define FLASH_KEY R32(0x40022004)
#define FLASH_STATE R32(0x4002200C)
#define FLASH_CONTROL R32(0x40022010)
#define FLASH_ADDRESS R32(0x40022014)
#define FLASH_FAST_KEY R32(0x40022024)

/* USB device */
#define USB_EP(n) R32(0x40005C00 + 4 * (n))
#define USB_CNTR R32(0x40005C40)
#define USB_ISTR R32(0x40005C44)
#define USB_DADDR R32(0x40005C4C)
#define USB_BTABLE R32(0x40005C50)
#define USB_PMA(at) R32(0x40006000 + 2 * (at))
#define EXTRAS R32(0x40023800) /* bit 1: the resistor that shows a computer we are there */

/* Watchdog of its own, about 40 kHz */
#define DOG_KEY R32(0x40003000)
#define DOG_PRESCALE R32(0x40003004)
#define DOG_RELOAD R32(0x40003008)

/* Core */
#define TICK_CONTROL R32(0xE000F000)
#define TICK_FLAG R32(0xE000F004)
#define TICK_COUNT R32(0xE000F008)
#define TICK_END R32(0xE000F010)
#define TICK_END_HIGH R32(0xE000F014)
#define ENABLE(n) R32(0xE000E100 + 4 * ((n) >> 5))
#define CORE_RESET R32(0xE000E048)
#define RESET_NOW 0xBEEF0080u
#define IRQ_TICK 12
#define IRQ_RADIO 64

#define CHIP_NUMBER R32(0x1FFFF7E8)
#define HZ 144000000u

#endif
