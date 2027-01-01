/* The registers of WCH's CH58x that our radio program uses. From WCH's public data sheet and headers. */
#ifndef OV_CH58X_H
#define OV_CH58X_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int s32;

#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))

/* System. The ones marked with a star open for 16 cycles after the two signs in SAFE. */
#define CLOCK R16(0x40001008)       /* * */
#define CLOCK_POWER R8(0x4000100A)  /* * */
#define PINS_MOVED R16(0x40001018)
#define SAFE R8(0x40001040)
#define WATCHDOG_COUNT R8(0x40001043)
#define RESET_CONTROL R8(0x40001046) /* * */
#define FLASH_SPEED R8(0x40001807)   /* * */

/* Pins. Port A, and B 0x20 higher. */
#define PIN_OUT(p) R32(0x400010A0 + 0x20 * (p))
#define PIN_SET(p) R32(0x400010A8 + 0x20 * (p))
#define PIN_PULL_UP(p) R32(0x400010B0 + 0x20 * (p))
#define PIN_STRONG(p) R32(0x400010B4 + 0x20 * (p)) /* output: 20 mA instead of 5; input: pull down */

/* Timer 0 */
#define TIMER_MODE R8(0x40002000)
#define TIMER_ASKS R8(0x40002002)
#define TIMER_FLAGS R8(0x40002006)
#define TIMER_END R32(0x4000200C)

/* Serial port n */
#define UART(n) (0x40003000 + 0x400 * (n))
#define UART_CONTROL(n) R8(UART(n))
#define UART_ASKS(n) R8(UART(n) + 1)
#define UART_FIFO(n) R8(UART(n) + 2)
#define UART_LINE(n) R8(UART(n) + 3)
#define UART_WHY(n) R8(UART(n) + 4)
#define UART_STATE(n) R8(UART(n) + 5)
#define UART_DATA(n) R8(UART(n) + 8)
#define UART_HEARD(n) R8(UART(n) + 10)
#define UART_WAITING(n) R8(UART(n) + 11)
#define UART_DIVISOR(n) R16(UART(n) + 12)
#define UART_PRESCALE(n) R8(UART(n) + 14)

/* Interrupts */
#define ENABLE(n) R32(0xE000E100 + 4 * ((n) >> 5))
#define SLEEP_CONTROL R32(0xE000ED10)
#define IRQ_TIMER 16
#define IRQ_RADIO 21
#define IRQ_UART0 26
#define IRQ_UART1 27
#define IRQ_UART2 33
#define IRQ_UART3 34

#define INTERRUPT __attribute__((interrupt))
#define HZ 80000000u

static inline u32 pause_interrupts(void)
{
    u32 was;
    __asm__ volatile("csrrci %0, mstatus, 8" : "=r"(was));
    return was & 8u;
}

static inline void resume_interrupts(u32 was)
{
    __asm__ volatile("csrs mstatus, %0" : : "r"(was));
}

#endif
