/*
 * OpenVelocity control-panel firmware. Written from scratch; contains no vendor code.
 *
 * Reads the panel's switches, buttons and three dials, reports them to the wheel base, and
 * drives the 18 panel lights. Hardware facts come from docs/firmware/part3-panel.md.
 *
 * Rules this program must keep:
 *  1. The message 36 02 03 always restarts into the loader. It is the way back to stock.
 *  2. No interrupts, and nothing in the main loop waits. A hang trips the watchdog.
 *  3. Only documented STM32F103 features at 72 MHz. The stock program overclocks the chip
 *     with undocumented registers; this one leaves them alone.
 */
#include "stm32f1.h"

#define WATCHDOG_KICK() (IWDG_KR = 0xAAAAu)

/* ---- clock and peripherals ---------------------------------------------------------- */

static u32 brr; /* USART2 divider for 921600 baud at the clock we got */

/* Switch off whatever the loader left running, so no stray interrupt can reach us. */
static void quiet(void)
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

static void clock_init(void)
{
    u32 wait;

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
    for (wait = 0; wait < 100000u && !(RCC_CR & (1u << 17)); wait++)
        ;
    if (RCC_CR & (1u << 17)) {
        RCC_CFGR = (7u << 18) | (1u << 16) | (4u << 8); /* crystal x 9 = 72 MHz, APB1 / 2 */
        brr = 39;                                       /* 36 MHz / 921600 */
    } else {
        /* Dead crystal: internal clock at 64 MHz, close enough to keep talking. */
        RCC_CFGR = (14u << 18) | (4u << 8);
        brr = 35;
    }
    RCC_CR |= 1u << 24;
    while (!(RCC_CR & (1u << 25)))
        ;
    RCC_CFGR |= 2u;
    while ((RCC_CFGR & 0xCu) != 8u)
        ;
}

/* Lights: 18 WS2812 on PB1 (TIM3 channel 4), then 300 us low so they show the data. */
#define LIGHTS 18u
#define LIGHT_BITS (LIGHTS * 24u)
#define LIGHT_TOTAL (LIGHT_BITS + 240u)
#define BIT_0 25u /* 0.35 us of 1.25 us */
#define BIT_1 58u /* 0.8 us */
static u8 light_wave[LIGHT_TOTAL];
static u8 lights_changed;

static u8 rx[256], tx[10];

static void pins_init(void)
{
    RCC_AHBENR |= 1u;
    RCC_APB2ENR = (1u << 11) | (1u << 3) | (1u << 2) | 1u; /* TIM1, ports B and A, AFIO */
    RCC_APB1ENR = (1u << 17) | (1u << 1) | 1u;             /* USART2, TIM3, TIM2 */

    AFIO_MAPR = 2u << 24; /* PA15, PB3 and PB4 are inputs, not JTAG. SWD debugging stays on. */
    /* Pull-ups on every input except PB14, which is active high. */
    GPIO_ODR(GPIOA) = 0x87C3u;
    GPIO_ODR(GPIOB) = 0xB1F8u;
    GPIO_CRL(GPIOA) = 0x88444B88u; /* PA0/1 dial 1, PA2/3 serial, PA6/7 dial 2 */
    GPIO_CRH(GPIOA) = 0x84444888u; /* PA8/9 dial 3, PA10 and PA15 buttons */
    GPIO_CRL(GPIOB) = 0x888884B4u; /* PB1 lights, PB3 to PB7 buttons */
    GPIO_CRH(GPIOB) = 0x88884448u; /* PB8 and PB12 to PB15 buttons */
}

static void dial_timer_init(u32 tim)
{
    TIM_ARR(tim) = 0xFFFFu;
    TIM_CCMR1(tim) = 0xF1F1u; /* both inputs, longest noise filter */
    TIM_SMCR(tim) = 3u;       /* count every edge of both signals */
    TIM_CR1(tim) = 1u;
}

static void link_init(void)
{
    USART2_BRR = brr;
    USART2_CR3 = 0xC0u; /* DMA both ways */
    DMA_CCR(6) = 0;
    DMA_CPAR(6) = USART2_DR;
    DMA_CMAR(6) = (u32)rx;
    DMA_CNDTR(6) = sizeof rx;
    DMA_CCR(6) = 0xA1u; /* circular receive */
    DMA_CCR(7) = 0;
    DMA_CPAR(7) = USART2_DR;
    DMA_CMAR(7) = (u32)tx;
    DMA_CNDTR(7) = 0;
    USART2_CR1 = 0x200Cu;
}

static void lights_init(void)
{
    TIM_ARR(TIM3) = 89u; /* 1.25 us per bit */
    TIM_CCMR2(TIM3) = 0x6800u;
    TIM_CCER(TIM3) = 1u << 12;
    TIM_EGR(TIM3) = 1u;
    TIM_DIER(TIM3) = 1u << 8; /* DMA on update */
    TIM_CR1(TIM3) = 1u;
    DMA_CCR(3) = 0;
    DMA_CPAR(3) = TIM3 + 0x40u;
    DMA_CMAR(3) = (u32)light_wave;
    DMA_CNDTR(3) = 0;
}

/* ---- lights ------------------------------------------------------------------------- */

static void lights_set(u8 red, u8 green, u8 blue)
{
    u32 colour = ((u32)green << 16) | ((u32)red << 8) | blue;
    u32 i;

    for (i = 0; i < LIGHT_BITS; i++)
        light_wave[i] = (colour >> (23u - i % 24u)) & 1u ? BIT_1 : BIT_0;
    lights_changed = 1;
}

static void lights_poll(void)
{
    if (!lights_changed || DMA_CNDTR(3))
        return;
    lights_changed = 0;
    DMA_CCR(3) = 0;
    DMA_CNDTR(3) = LIGHT_TOTAL;
    DMA_CCR(3) = 0x191u; /* bytes to a 16-bit register, once */
}

/* ---- messages from the wheel base --------------------------------------------------- */

static void restart(void)
{
    SCB_AIRCR = 0x05FA0004u;
    for (;;)
        ;
}

static void handle_message(const u8 *m, u32 length)
{
    u32 sum = 0, i;

    if (length >= 3 && m[0] == 0x36 && m[1] == 0x02 && m[2] == 0x03)
        restart();
    if (length >= 3 && m[0] == 0x45 && m[1] == 0xA0) {
        if (m[2])
            lights_set(200, 200, 0);
        else
            lights_set(0, 0, 0);
    } else if (length >= 7 && m[0] == 0x03 && m[1] == 0x21) {
        for (i = 0; i < 5; i++)
            sum += m[i];
        if (sum == (m[5] | (u32)m[6] << 8))
            lights_set(m[2], m[3], m[4]);
    }
}

/* Called every millisecond. A message ends when the line has been quiet for a whole one. */
static void link_poll(void)
{
    static u8 start, seen;
    u8 message[7], head = (u8)(sizeof rx - DMA_CNDTR(6)), length, i;

    if (head != seen) {
        seen = head;
        return;
    }
    length = (u8)(head - start);
    if (!length)
        return;
    for (i = 0; i < sizeof message; i++)
        message[i] = rx[(u8)(start + i)];
    start = head;
    handle_message(message, length);
}

/* ---- controls ----------------------------------------------------------------------- */

/* Report bit for each input: bits 0-7 are byte 2 of the report, bits 8-15 are byte 3. */
static const struct { u8 port_b, pin, bit; } buttons[] = {
    {1, 14, 0}, {1, 4, 1}, {1, 5, 2}, {1, 6, 3}, {1, 7, 4}, /* T1 to T5 */
    {1, 13, 5}, {1, 8, 6}, {0, 15, 7}, {1, 3, 8},           /* B1 to B4 */
    {1, 13, 15},                                            /* stock repeats B1 here */
};
#define BUTTONS (sizeof buttons / sizeof buttons[0])
#define HOLD_MS 15u /* after a change, ignore contact bounce for this long */

static u16 button_bits;

static void buttons_poll(void)
{
    static u8 hold[BUTTONS];
    u32 a = GPIO_IDR(GPIOA), b = GPIO_IDR(GPIOB) ^ (1u << 14), i;

    for (i = 0; i < BUTTONS; i++) {
        u32 pressed = !((buttons[i].port_b ? b : a) >> buttons[i].pin & 1u);
        u32 was = button_bits >> buttons[i].bit & 1u;

        if (hold[i])
            hold[i]--;
        else if (pressed != was) {
            button_bits ^= (u16)(1u << buttons[i].bit);
            hold[i] = HOLD_MS;
        }
    }
}

static u16 dial2;

/* Dial 2 has no timer of its own: the lights use it. Called on every pass of the loop. */
static void dial2_poll(void)
{
    static const s8 step[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
    static u8 state;

    state = (u8)((state << 2 | (GPIO_IDR(GPIOA) >> 6 & 3u)) & 15u);
    dial2 = (u16)(dial2 + step[state]);
}

/* The base expects each movement to be repeated in 11 reports, as stock does. */
static void report(void)
{
    static u16 reference[3];
    static u8 move[3], count;
    u16 now[3];
    u32 sum = 0, i;

    now[0] = (u16)TIM_CNT(TIM2);
    now[1] = dial2;
    now[2] = (u16)TIM_CNT(TIM1);
    if (++count > 10) {
        count = 0;
        for (i = 0; i < 3; i++) {
            s16 delta = (s16)(now[i] - reference[i]);

            move[i] = 0;
            if (delta > 3 || delta < -3) {
                move[i] = (u8)-delta;
                reference[i] = now[i];
            }
        }
    }
    if (DMA_CNDTR(7)) /* the last report is still going out */
        return;
    tx[0] = 0x80;
    tx[1] = 0x36;
    tx[2] = (u8)button_bits;
    tx[3] = (u8)(button_bits >> 8);
    tx[4] = move[0];
    tx[5] = move[1];
    tx[6] = move[2];
    tx[7] = 1;
    for (i = 0; i < 8; i++)
        sum += tx[i];
    tx[8] = (u8)sum;
    tx[9] = (u8)(sum >> 8);
    DMA_CCR(7) = 0;
    DMA_CNDTR(7) = sizeof tx;
    DMA_CCR(7) = 0x91u;
}

int main(void)
{
    u32 ms = 0, refresh = 0;

    IWDG_KR = 0x5555u; /* watchdog: 1.6 s */
    IWDG_PR = 3u;
    IWDG_RLR = 0x7FFu;
    WATCHDOG_KICK();
    IWDG_KR = 0xCCCCu;

    quiet();
    clock_init();
    pins_init();
    dial_timer_init(TIM1);
    dial_timer_init(TIM2);
    link_init();
    lights_init();
    lights_set(0, 0, 0);

    SYST_RVR = 72000u - 1u;
    SYST_CVR = 0;
    SYST_CSR = 5u;

    for (;;) {
        dial2_poll();
        if (!(SYST_CSR & (1u << 16)))
            continue;
        /* once a millisecond */
        WATCHDOG_KICK();
        buttons_poll();
        link_poll();
        if (++refresh >= 100u) { /* repairs lights that caught a glitch */
            refresh = 0;
            lights_changed = 1;
        }
        lights_poll();
        if (++ms >= 5u) {
            ms = 0;
            report();
        }
    }
}

/* ---- start-up ----------------------------------------------------------------------- */

extern u32 _data_load, _data_start, _data_end, _bss_start, _bss_end, _stack_top;

void reset_handler(void)
{
    u32 *from = &_data_load, *to;

    SCB_VTOR = 0x08010000u;
    for (to = &_data_start; to < &_data_end;)
        *to++ = *from++;
    for (to = &_bss_start; to < &_bss_end;)
        *to++ = 0;
    main();
}

/* Nothing should ever interrupt us. If something does, start again. */
void fault_handler(void) { restart(); }

__attribute__((section(".vectors"), used)) static const void *const vectors[84] = {
    &_stack_top, (void *)reset_handler, [2 ... 83] = (void *)fault_handler,
};
