/*
 * Start-up shared by our firmware for the panel and main chips. Contains no vendor code.
 * No interrupts are used: anything unexpected restarts the chip.
 */
#include "start.h"

void watchdog_init(void)
{
    /* 200 ms. Its clock may be off by half: 133 ms at the fastest, and rewriting a flash page can take
     * 112. 267 ms at the slowest, the longest a hang can hold a force. */
    IWDG_KR = 0x5555u;
    IWDG_PR = 3u;
    IWDG_RLR = 249u;
    WATCHDOG_KICK();
    IWDG_KR = 0xCCCCu;
}

EARLY void restart(void)
{
    SCB_AIRCR = 0x05FA0004u;
    for (;;)
        ;
}

/* Switch off whatever the loader left running, so no stray interrupt can reach us. */
void quiet(void)
{
    u32 i;

    SYST_CSR = 0;
    for (i = 1; i <= 7; i++)
        DMA_CCR(i) = 0;
    /* every documented peripheral except the backup and power blocks */
    RCC_APB2RSTR = 0x7E7Du;
    RCC_APB1RSTR = 0x02FEC83Fu;
    RCC_APB2RSTR = 0;
    RCC_APB1RSTR = 0;
    for (i = 0; i < 2; i++) {
        NVIC_ICER(i) = 0xFFFFFFFFu;
        NVIC_ICPR(i) = 0xFFFFFFFFu;
    }
}

int clock_init(void)
{
    u32 wait;
    int crystal;

    /* The loader leaves its own clock setup behind: go back to the internal 8 MHz first. */
    RCC_CR |= 1u;
    while (!(RCC_CR & 2u))
        ;
    RCC_CFGR = 0;
    while (RCC_CFGR & 0xCu)
        ;
    RCC_CR = (RCC_CR & 0xF8u) | 1u;
    RCC_CIR = 0;
    FLASH_ACR = 0x12u; /* prefetch, 2 wait states */

    RCC_CR |= 1u << 16; /* 8 MHz crystal */
    /* Up to about 50 ms, well inside the watchdog. A good crystal needs a few. */
    for (wait = 0; wait < 40000u && !(RCC_CR & (1u << 17)); wait++)
        ;
    crystal = (RCC_CR >> 17) & 1u;
    if (crystal) {
        RCC_CFGR = (7u << 18) | (1u << 16) | (4u << 8); /* crystal x 9 = 72 MHz, APB1 / 2 */
    } else {
        /* Dead crystal: internal clock at 64 MHz, close enough to keep talking. */
        RCC_CFGR = (14u << 18) | (4u << 8);
    }
    RCC_CR |= 1u << 24;
    while (!(RCC_CR & (1u << 25)))
        ;
    RCC_CFGR |= 2u;
    while ((RCC_CFGR & 0xCu) != 8u)
        ;
    return crystal;
}

/* The compiler calls these to copy and clear structures. */
void *memcpy(void *to, const void *from, u32 length)
{
    u8 *t = to;
    const u8 *f = from;

    while (length--)
        *t++ = *f++;
    return to;
}

void *memset(void *to, int value, u32 length)
{
    u8 *t = to;

    while (length--)
        *t++ = (u8)value;
    return to;
}

extern u32 _data_load, _data_start, _data_end, _bss_start, _bss_end, _stack_top;

__attribute__((weak, section(".early"))) void check_program(void) {}

EARLY void reset_handler(void)
{
    u32 *from = &_data_load, *to;

    /* The loader's millisecond tick may still be on. Without this, it would restart us in the middle
     * of asking for the loader, over and over. */
    __asm volatile("cpsid i");
    SCB_VTOR = 0x08010000u;
    check_program();
    for (to = &_data_start; to < &_data_end;)
        *to++ = *from++;
    for (to = &_bss_start; to < &_bss_end;)
        *to++ = 0;
    main();
}

/* Nothing should ever interrupt us. If something does, start again. */
EARLY void fault_handler(void) { restart(); }

__attribute__((section(".vectors"), used)) static const void *const vectors[84] = {
    &_stack_top, (void *)reset_handler, [2 ... 83] = (void *)fault_handler,
};
