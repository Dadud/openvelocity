/*
 * Our program for the standard rim's chip, a WCH CH32V208. SIMULATION ONLY: it has never run on a chip.
 *
 * It reads the buttons, paddles and dials, tells the base every 5 ms, and shows the colors the base answers with.
 *
 * Written from the facts in docs/firmware/rim.md. Contains no vendor code.
 * What stock's program does and this one doesn't is listed in docs/firmware/own-rim.md.
 */
#include "plug.h"
#include "rim.h"

#define TICK_US 625u
#define ROUND 6u   /* ticks between two looks at the controls */
#define SPEAK 8u   /* ticks between two messages */
#define DIAL 11u   /* rounds one dial reading is told for, as the base expects */
#define GONE 350u  /* messages without an answer until the base counts as gone */
#define BLINK 120u /* rounds on, rounds off */
#define HOLD 1333u /* rounds SELECT has to be held from the start to ask for the loader: 5 s */
#define SIZE 16u

#define LIGHTS 20u
#define FIRST 3u     /* the first three stay dark */
#define BITS (24u * LIGHTS)
#define READINGS 12u /* six of each paddle */

enum { A, B, C, D };

/* Which pin each bit of message bytes 4 and 5 is, lowest first. Pressed is low. */
static const u8 BUTTON[16][2] = {
    {C, 10}, {C, 11}, {B, 14}, {B, 15}, {C, 6}, {C, 12}, {B, 13}, {B, 12},
    {A, 15}, {C, 7}, {A, 0}, {A, 1}, {A, 8}, {A, 9}, {B, 8}, {B, 9},
};
static const u8 WAY[4][2] = {{D, 2}, {B, 5}, {B, 4}, {B, 3}}; /* up, right, down, left */
/* From those four as bits to the direction: 0 up, then clockwise in eighths, 8 for none. */
static const u8 DIRECTION[16] = {8, 0, 2, 1, 4, 8, 3, 8, 6, 7, 8, 8, 5, 8, 8, 8};

static volatile u32 ticks;
static volatile u16 readings[READINGS];
static u8 widths[BITS + 2]; /* the two at the end keep the line low */
static u8 message[SIZE];
static u8 color[3], shown[3];
static u8 switched_off, drawn;

void *memset(void *to, int value, __SIZE_TYPE__ length)
{
    u8 *p = to;
    while (length--)
        *p++ = (u8)value;
    return to;
}

void *memcpy(void *to, const void *from, __SIZE_TYPE__ length)
{
    u8 *p = to;
    const u8 *q = from;
    while (length--)
        *p++ = *q++;
    return to;
}

void tick_interrupt(void) INTERRUPT;
void tick_interrupt(void)
{
    TICK_FLAG = 0;
    ticks++;
}

static void watchdog(void)
{
    DOG_KEY = 0xAAAAu;
}

void wait_ms(u32 ms)
{
    u32 from = ticks;

    while (ticks - from <= ms * 1000u / TICK_US) {
        watchdog();
        __asm__ volatile("wfi");
    }
}

/* -- chip ----------------------------------------------------------------------------------------------- */

static void clock_init(void)
{
    /* Back to the chip's own clock first: the loader may have left another one running. */
    RCC_CTLR |= 1u;
    while (!(RCC_CTLR & 2u))
        ;
    RCC_CFGR0 &= ~3u;
    while (RCC_CFGR0 & 12u)
        ;
    RCC_CTLR &= ~(1u << 24);
    RCC_CTLR |= 1u << 16;
    while (!(RCC_CTLR & 1u << 17))
        ;
    /* 8 MHz from the crystal, times 18. Half of it for the slow parts, a third for USB, an eighth for the converter. */
    RCC_CFGR0 = 2u << 22 | 15u << 18 | 1u << 16 | 3u << 14 | 4u << 8;
    RCC_CTLR |= 1u << 24;
    while (!(RCC_CTLR & 1u << 25))
        ;
    RCC_CFGR0 |= 2u;
    while ((RCC_CFGR0 & 12u) != 8u)
        ;
    RCC_AHB |= 0x30041u; /* DMA, checksums, radio */
    RCC_APB2 |= 0x23Du;  /* pins A to D, converter 1 */
    RCC_APB1 |= 7u;      /* timers 2 to 4 */
}

static void clockwork_init(void)
{
    TICK_CONTROL = 0;
    TICK_FLAG = 0;
    TICK_COUNT = 0;
    TICK_END = HZ / 8u / 1000000u * TICK_US - 1u;
    TICK_END_HIGH = 0;
    TICK_CONTROL = 0xBu; /* on, interrupt, start over by itself */
    ENABLE(IRQ_TICK) = 1u << IRQ_TICK;

    DOG_KEY = 0x5555u;
    DOG_PRESCALE = 4; /* 40 kHz / 64 */
    DOG_RELOAD = 250; /* 0.4 s */
    DOG_KEY = 0xAAAAu;
    DOG_KEY = 0xCCCCu;
}

static void pin(u32 port, u32 number, u32 setup)
{
    u32 shift = 4u * (number & 7u);

    PIN_SETUP(port, number) = (PIN_SETUP(port, number) & ~(15u << shift)) | setup << shift;
}

static void pulled_up(u32 port, u32 number)
{
    PIN_ON(port) = 1u << number;
    pin(port, number, 8);
}

static void dial_init(u32 timer)
{
    TIM_CTLR1(timer) = 0;
    TIM_RELOAD(timer) = 0xFFFFu;
    TIM_PRESCALE(timer) = 0;
    TIM_CHCTLR1(timer) = 0x6161u; /* both inputs, and a pulse shorter than a few clocks doesn't count */
    TIM_CCER(timer) = 0x11u;
    TIM_SMCFGR(timer) = 3; /* count both edges of both */
    TIM_COUNT(timer) = 0;
    TIM_CTLR1(timer) = 1;
}

static void inputs_init(void)
{
    u32 i;

    for (i = 0; i < 16; i++)
        pulled_up(BUTTON[i][0], BUTTON[i][1]);
    for (i = 0; i < 4; i++)
        pulled_up(WAY[i][0], WAY[i][1]);
    for (i = 6; i < 8; i++) {
        pulled_up(A, i);
        pulled_up(B, i);
    }
    dial_init(3);
    dial_init(4);

    /* The paddles go round for ever without us. */
    pin(B, 1, 0);
    pin(C, 2, 0);
    DMA_CONTROL(1) = 0;
    DMA_PART(1) = ADC_DATA;
    DMA_MEMORY(1) = (u32)readings;
    DMA_COUNT(1) = READINGS;
    DMA_CONTROL(1) = 0x5A1u; /* 16 bits each, step through memory, start over */
    ADC_CTLR1 = 0x100u;
    ADC_CTLR2 = 0xE0003u;
    ADC_SAMPLE1 = 7u << 6;  /* channel 12 */
    ADC_SAMPLE2 = 7u << 27; /* channel 9, both as slow as it goes */
    ADC_LIST1 = 1u << 20;   /* two in turn */
    ADC_LIST3 = 9u | 12u << 5;
    wait_ms(1);
    ADC_CTLR2 |= 8u;
    while (ADC_CTLR2 & 8u)
        ;
    ADC_CTLR2 |= 4u;
    while (ADC_CTLR2 & 4u)
        ;
    ADC_CTLR1 |= 1u << 26; /* the chip's own amplifier before the converter, as stock has it */
    ADC_CTLR2 |= 0x100u;
    ADC_CTLR2 |= 0x500000u;
}

/* -- lights --------------------------------------------------------------------------------------------- */

static void lights_init(void)
{
    TIM_CTLR1(2) = 0;
    TIM_PRESCALE(2) = 1;
    TIM_RELOAD(2) = 90; /* 1.26 us for each bit */
    TIM_WIDTH4(2) = 0;
    TIM_CHCTLR2(2) = 0x6800u;
    TIM_CCER(2) = 0x1000u;
    TIM_LOAD(2) = 1;
    TIM_DMA(2) = 0x1000u;
    TIM_CTLR1(2) = 1;
    pin(A, 3, 11);
}

/* Call at least 1 ms apart: the last pulses have to be out. */
static void draw(const u8 *rgb)
{
    u32 i, bit, word;
    u8 *to = widths;

    for (i = 0; i < LIGHTS; i++) {
        u32 r = rgb[0], g = rgb[1], b = rgb[2];

        if (i < FIRST) {
            r = g = b = 0;
        } else if (i == 7u || i == 15u) { /* these two are much brighter. Stock never lets them go out */
            r = r > 5u ? r / 5u : 2u;
            g = g > 5u ? g / 5u : 2u;
            b = b > 5u ? b / 5u : 2u;
        }
        word = g << 16 | r << 8 | b;
        for (bit = 24; bit--;)
            *to++ = word >> bit & 1u ? 65 : 25;
    }
    DMA_CONTROL(7) = 0;
    DMA_PART(7) = (u32)&TIM_WIDTH4(2);
    DMA_MEMORY(7) = (u32)widths;
    DMA_COUNT(7) = sizeof widths;
    DMA_CONTROL(7) = 0x3191u; /* out, 8 bits to 16, step through memory, first in line */
}

static void lights(void)
{
    static const u8 dark[3], calling[3] = {150, 150, 0};
    static u32 rounds;
    const u8 *now = color;

    if (link_silence() >= GONE) {
        now = switched_off || rounds % (2u * BLINK) >= BLINK ? dark : calling;
        rounds++;
    } else {
        rounds = 0;
        if (switched_off)
            now = dark;
    }
    if (drawn && now[0] == shown[0] && now[1] == shown[1] && now[2] == shown[2])
        return;
    memcpy(shown, now, 3);
    drawn = 1;
    draw(now);
}

static void from_base(void)
{
    u8 m[64];
    u32 length = link_answer(m);

    if (length < 8u || m[0] != 0x24)
        return;
    if (m[1] == 0x01 && m[2] == 1 && m[3] == 1)
        switched_off = 1;
    else if (m[1] == 0x0F && m[2] == 2 && m[3] == 1)
        memcpy(color, m + 4, 3);
}

/* -- controls ------------------------------------------------------------------------------------------- */

static u32 low(const u8 *where)
{
    return ~PIN_READ(where[0]) >> where[1] & 1u;
}

static void dials(void)
{
    static u8 rounds;
    static u16 before[2];
    u32 i;

    if (++rounds < DIAL)
        return;
    rounds = 0;
    for (i = 0; i < 2; i++) {
        u16 now = (u16)TIM_COUNT(3 + i);
        s32 moved = (s16)(u16)(now - before[i]);

        before[i] = now;
        message[12 + i] = (u8)(moved > 127 ? 127 : moved < -127 ? -127 : moved);
    }
}

static void controls(void)
{
    u32 i, bits = 0, way = 0, left = 0, right = 0, sum = 0;

    for (i = 0; i < 16; i++)
        bits |= low(BUTTON[i]) << i;
    for (i = 0; i < 4; i++)
        way |= low(WAY[i]) << i;
    for (i = 0; i < READINGS; i += 2) {
        left += readings[i];
        right += readings[i + 1];
    }
    left /= 30; /* a fifth of the average, 0 to 819: what the base knows */
    right /= 30;
    dials();
    message[0] = 0x24;
    message[1] = 1;
    message[2] = 2;
    message[3] = 1;
    message[4] = (u8)bits;
    message[5] = (u8)(bits >> 8);
    message[6] = (u8)(way << 4);
    message[7] = DIRECTION[way];
    message[8] = (u8)right;
    message[9] = (u8)(right >> 8);
    message[10] = (u8)left;
    message[11] = (u8)(left >> 8);
    for (i = 0; i < 14; i++)
        sum += message[i];
    message[14] = (u8)sum;
    message[15] = (u8)(sum >> 8);
}

/* -- the loader ----------------------------------------------------------------------------------------- */

#define MARK 0x0801F800u  /* the page stock's loader looks at */
#define TRIAL 0x0801F700u /* ours: which build this is, and how far it got */
#define TRIAL_MS 60000u   /* a computer that looks for a driver first takes its time */

/* Empty one page of 256 bytes and fill it: two words, then zeros. */
static void page(u32 at, u32 first, u32 second)
{
    u32 i, was = pause_interrupts();

    watchdog();
    FLASH_KEY = 0x45670123u;
    FLASH_KEY = 0xCDEF89ABu;
    FLASH_FAST_KEY = 0x45670123u;
    FLASH_FAST_KEY = 0xCDEF89ABu;
    FLASH_CONTROL |= 1u << 17;
    FLASH_ADDRESS = at;
    FLASH_CONTROL |= 1u << 6;
    while (FLASH_STATE & 1u)
        ;
    FLASH_CONTROL &= ~(1u << 17);
    FLASH_CONTROL |= 1u << 16;
    while (FLASH_STATE & 3u)
        ;
    for (i = 0; i < 64; i++) {
        R32(at + 4 * i) = i == 0 ? first : i == 1 ? second : 0u;
        while (FLASH_STATE & 2u)
            ;
    }
    FLASH_CONTROL |= 1u << 21;
    while (FLASH_STATE & 1u)
        ;
    FLASH_CONTROL &= ~(1u << 16);
    FLASH_CONTROL |= 0x8080u; /* locked again */
    resume_interrupts(was);
}

/* Leave the mark stock's loader looks for, and restart. Only a new program sent over the rim's own plug ends that. */
static void update(void)
{
    page(MARK, 0x12345678u, 0);
    for (;;)
        CORE_RESET = RESET_NOW;
}

/* A new build is on trial until a computer has set it up once: only then is there a way to ask it for the loader. If that
   doesn't happen, or it stops, it goes to the loader by itself. Called at the start, and then again and again. */
static void trial(int start)
{
    enum { STARTED = 1, REACHED = 2 };
    extern const u32 _start[], _image_end[];
    static u32 build, since;
    const u32 *word;
    int crashed = (RCC_REASON & 3u << 28) != 0;

    if (start) {
        RCC_REASON |= 1u << 24; /* or the loader's or the last program's trouble would count as ours */
        since = ticks;
        for (build = 0x811C9DC5u, word = _start; word < _image_end; word++)
            build = (build ^ *word) * 0x01000193u;
        if (R32(TRIAL) != build) {
            page(TRIAL, build, STARTED);
            return;
        }
    }
    if (!build || R32(TRIAL + 4) == REACHED) {
        build = 0; /* done: no more looking */
    } else if (usb_reached()) {
        page(TRIAL, build, REACHED);
    } else if ((start && crashed) || ticks - since > TRIAL_MS * 1000u / TICK_US) {
        update();
    }
}

int main(void)
{
    u32 last_round, last_message, held = 1;

    clock_init();
    clockwork_init();
    resume_interrupts(8);
    trial(1);
    inputs_init();
    lights_init();
    usb_start();
    wait_ms(5); /* the paddles' first readings */
    controls();
    link_start(CHIP_NUMBER);
    last_round = last_message = ticks;
    for (;;) {
        u32 now = ticks;

        watchdog();
        plug_poll();
        from_base();
        if (now - last_round >= ROUND) {
            last_round += ROUND;
            trial(0);
            controls();
            usb_controls(message);
            lights();
            /* SELECT held from the start, with no base answering: a way to the loader should our USB part not work. */
            held = held && message[4] >> 7 ? held + 1u : 0u;
            if (usb_wants_update() || (held > HOLD && link_silence() >= GONE))
                update();
        }
        if (now - last_message >= SPEAK) {
            last_message += SPEAK;
            link_send(message, SIZE);
        }
        __asm__ volatile("wfi");
    }
}
