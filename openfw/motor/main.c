/*
 * Our program for the motor chip. SIMULATION ONLY. It must not run on a wheel: docs/safety.md says what has to
 * come first, and software alone can't meet that.
 *
 * It turns the force a game asks for into current in the motor, finds the wheel's center, and keeps the end stops.
 * Written from the facts in docs/firmware/part2-motor.md and own-motor.md. Contains no vendor code.
 *
 * Rules this program must keep:
 *  1. Never more than stock: its largest force, its voltage and current limits, its heat limit.
 *  2. Any fault switches the stage off, and it stays off until the power goes.
 *  3. No force without the main chip: 0.2 s of silence ends it. Stock keeps the last force for ever.
 *     Finding the center is the exception: the main chip says nothing meanwhile, so that goes on with its small fixed push.
 *  4. It never writes the loader, and saves only the two angles stock saves, with the stage off.
 *  5. The watchdog is fed only while both the main loop and the fast loop run.
 */
#include "motor.h"

#define LINK 0x40015000u       /* to the main chip */
#define ACCESSORY 0x40005000u  /* to the panel */
#define DMA2_(n, r) REG32(0x40020408u + 20u * ((n) - 1u) + (r))
#define RX 512u                /* a power of two */

#define CENTER 0x0804E000u
#define CENTER_KEY 0x11FF7D38u
#define START_ANGLE 0x0804F000u
#define START_KEY 0x11FF7448u

#define SEARCH_PUSH 2700.0f    /* stock's fixed voltage: about 1.9 rad/s */
#define CLOSE 29               /* counts from the center */
#define TURN_IN_MS 1500u

static u8 rx[RX], panel_rx[256], tx[30], forward[3];
static u16 heat[20];
static u8 panel_bits[5];
static u32 now_ms, heard_at, panel_at, quiet_until, tail, panel_tail;
static u32 asked, aligned, state_ms, answers[3];
static u32 centering;             /* the maker's app sets the center: 1 no force, 2 here it is */
static s32 zero;

extern u32 _data_load, _data_start, _data_end, _bss_start, _bss_end, _stack_top;
int main(void);

/* ---- start ---- */

EARLY void restart(void)
{
    SCB_AIRCR = 0x05FA0004u;
    for (;;)
        ;
}

EARLY void fault_handler(void)
{
    TIM_CCER(TIM1) = 0x1000u;
    restart();
}

EARLY void reset_handler(void)
{
    u32 *from = &_data_load, *to;

    __asm volatile("cpsid i");
    SCB_VTOR = 0x08006000u;
    REG32(0xE000ED88u) = 0xFu << 20; /* the floating-point unit */
    __asm volatile("dsb\nisb");
    for (to = &_data_start; to < &_data_end;)
        *to++ = *from++;
    for (to = &_bss_start; to < &_bss_end;)
        *to++ = 0;
    main();
}

__attribute__((section(".vectors"), used)) static const void *const vectors[96] = {
    &_stack_top, (void *)reset_handler, [2 ... 33] = (void *)fault_handler, (void *)current_interrupt,
    [35 ... 95] = (void *)fault_handler,
};

void *memset(void *to, int value, u32 length)
{
    u8 *t = to;

    while (length--)
        *t++ = (u8)value;
    return to;
}

static void kick(void) { IWDG_KR = 0xAAAAu; }

/* As stock leaves them: 144 MHz from the crystal, half of that for the serial ports and the sensor. */
static void clocks(void)
{
    RCC_CR |= 1u;
    while (!(RCC_CR & 2u))
        ;
    RCC_CFGR = 0;
    while (RCC_CFGR & 0xCu)
        ;
    RCC_CR = (RCC_CR & 0xF8u) | 1u | 1u << 16;
    FLASH_ACR = 0xA4u;
    while (!(RCC_CR & 1u << 17))
        ; /* no crystal, no motor: the watchdog restarts us */
    RCC_CFGR = 0x08052400u;
    RCC_CR |= 1u << 24;
    while (!(RCC_CR & 1u << 25))
        ;
    RCC_CFGR |= 2u;
    while ((RCC_CFGR & 0xCu) != 8u)
        ;
}

static void pins(void)
{
    RCC_AHBENR = 0xF017u;
    REG32(0x4002102Cu) = 0x3801u;    /* the converters' own clock */
    REG32(0x40021030u) = 0x3800u;
    RCC_APB2ENR = 0x229FDu;
    RCC_APB1ENR = 0x901840C4u;
    REG32(0x40010004u) = 0x0F000800u; /* which pins timer 1, the sensor and the links come out on */
    REG32(0x40010020u) = 0x40003000u;
    REG32(0x40010024u) = 0x3u;
    /* Levels first. What PC6, PC13 to 15, PD13, PD15, PE7 and PE15 lead to is unknown, so they are as in stock. */
    GPIO_BSRR(GPIOE) = 1u << 10;     /* sensor not selected */
    GPIO_ODR(GPIOC) = 0x2000u;
    GPIO_ODR(GPIOD) = 0x1400u;
    GPIO_CRL(GPIOA) = 0x00040000u;
    GPIO_CRL(GPIOB) = 0xB4884800u;
    GPIO_CRL(GPIOC) = 0x43444400u;
    GPIO_CRH(GPIOC) = 0x338B4B4Bu;
    GPIO_CRH(GPIOD) = 0x34384844u;
    GPIO_CRL(GPIOE) = 0x34444B44u;
    GPIO_CRH(GPIOE) = 0x44B4B340u;
}

/* The amplifiers in front of the converters, and the two comparators that can cut the stage without us. As stock. */
static void analog(void)
{
    REG32(0x40002000u) = 0x8201u;
    REG32(0x40002010u) = 0x8101u;
    REG32(0x40002494u) = 0x3CF9u;
    REG32(0x40002414u) = 0x7A9u;
    REG32(0x40002418u) = 1u;
    REG32(0x40002410u) = 0x87u;
    REG32(0x40002474u) = 0x7A9u;
    REG32(0x40002478u) = 1u;
    REG32(0x40002470u) = 0x509u;
    PWR_CR = 0xF0u;                   /* the monitor of the chip's own supply, at its highest level */
    REG32(0x40001820u) = 0x400u;
}

static void timers(void)
{
    TIM_ARR(TIM4) = 2000u;            /* the supply's burn-off */
    TIM_PSC(TIM4) = 1u;
    TIM_CCR2(TIM4) = 0;
    TIM_CCMR1(TIM4) = 0x6800u;
    TIM_EGR(TIM4) = 1u;
    TIM_CCER(TIM4) = 0x10u;
    TIM_CR1(TIM4) = 0x81u;

    TIM_CR1(TIM1) = 0x20u;            /* up and down: the currents are read in the middle */
    TIM_ARR(TIM1) = 3999u;
    TIM_PSC(TIM1) = 0;
    TIM_CCER(TIM1) = 0;
    TIM_CCMR1(TIM1) = 0x6868u;
    TIM_CCMR2(TIM1) = 0x6068u;
    TIM_CCR1(TIM1) = TIM_CCR2(TIM1) = TIM_CCR3(TIM1) = 1999u;
    TIM_CCR4(TIM1) = 0xF6Du;
    TIM_EGR(TIM1) = 1u;
    TIM_BDTR(TIM1) = 0x3C72u;         /* dead time, and the comparators may cut it off */
    TIM_CCER(TIM1) = 0x1000u;
    TIM_BDTR(TIM1) = 0xBC72u;
}

static void converters(void)
{
    ADC_CR1(ADC_A) = 0x50100u;
    ADC_CR1(ADC_B) = 0x50100u;
    ADC_SMPR2(ADC_A) = 0x40200u;
    ADC_JSQR(ADC_A) = 0x130C00u;     /* a winding, then the supply */
    ADC_SMPR2(ADC_B) = 0x200u;
    ADC_JSQR(ADC_B) = 0x18000u;      /* the other winding */
    ADC_CR2(ADC_A) = 0x9001u;
    ADC_CR2(ADC_B) = 0x9001u;
    ADC_CR2(ADC_A) = 0x9005u;        /* calibrate */
    ADC_CR2(ADC_B) = 0x9005u;
    while (ADC_CR2(ADC_A) & 4u || ADC_CR2(ADC_B) & 4u)
        ;
    ADC_SR(ADC_A) = 0;
    ADC_SR(ADC_B) = 0;
    ADC_CR1(ADC_A) = 0x50180u;       /* tell us when both are there */

    DMA2_(8u, 4u) = 20u;             /* the temperature, over and over */
    DMA2_(8u, 8u) = ADC_D + 0x4Cu;
    DMA2_(8u, 12u) = (u32)heat;
    DMA2_(8u, 0u) = 0x25A1u;
    ADC_CR1(ADC_D) = 0x100u;
    ADC_SMPR2(ADC_D) = 0x1C0000u;
    ADC_SQR3(ADC_D) = 6u;
    ADC_CR2(ADC_D) = 0xE0103u;
    ADC_CR2(ADC_D) = 0xE0107u;
    while (ADC_CR2(ADC_D) & 4u)
        ;
    ADC_CR2(ADC_D) = 0x5E0103u;
}

static void links(void)
{
    SPI_I2S = 0;
    SPI_CRC = 7u;
    SPI_CR2 = 4u;
    SPI_CR1 = 0x365u;

    USART_BRR(LINK) = 18u;           /* 4,000,000 baud */
    USART_CR3(LINK) = 0xC0u;
    DMA2_(1u, 4u) = RX;
    DMA2_(1u, 8u) = LINK + 4u;
    DMA2_(1u, 12u) = (u32)rx;
    DMA2_(1u, 0u) = 0x30A1u;
    DMA2_(2u, 8u) = LINK + 4u;
    DMA2_(2u, 12u) = (u32)tx;
    USART_CR1(LINK) = 0x200Cu;

    USART_BRR(ACCESSORY) = 78u;      /* 921,600 baud */
    USART_CR3(ACCESSORY) = 0xC0u;
    DMA_CNDTR(8) = sizeof panel_rx;
    DMA_CPAR(8) = ACCESSORY + 4u;
    DMA_CMAR(8) = (u32)panel_rx;
    DMA_CCR(8) = 0x20A1u;
    DMA_CPAR(1) = ACCESSORY + 4u;
    DMA_CMAR(1) = (u32)forward;
    USART_CR1(ACCESSORY) = 0x200Cu;
}

/* ---- saved angles ---- */

static u32 word(u32 at) { return *(const volatile u32 *)at; }

static void flash_wait(void)
{
    while (FLASH_SR & 1u)
        ;
}

/* Inlined, so that openfw/check.py can see which page each call means. */
static inline __attribute__((always_inline)) void erase(u32 page)
{
    FLASH_CR = 2u;
    FLASH_AR = page;
    FLASH_CR = 0x42u;
    flash_wait();
    kick();
}

static inline __attribute__((always_inline)) void put(u32 at, u32 value)
{
    FLASH_CR = 1u;
    *(volatile u32 *)at = value;
    flash_wait();
}

/* The chip stands still while it writes, so the stage has to be off: this waits for the fast loop to see to that. */
static void flash_open(void)
{
    u32 since = rounds;

    state = IDLE;
    while (rounds - since < 3u)
        ;
    kick();
    ADC_CR1(ADC_A) = 0x50100u; /* the fast loop can't run meanwhile */
    FLASH_KEYR = 0x45670123u;
    FLASH_KEYR = 0xCDEF89ABu;
}

static void flash_close(void)
{
    FLASH_CR = 0x80u;
    ADC_SR(ADC_A) = 0;
    ADC_CR1(ADC_A) = 0x50180u;
    kick();
}

/* Same places and form as stock. The key goes last: a save that was cut off doesn't count. */
static void start_save(u32 angle)
{
    flash_open();
    erase(START_ANGLE);
    put(START_ANGLE + 4u, angle);
    put(START_ANGLE, START_KEY);
    flash_close();
}

/* The wheel stands where its center should be. Like stock, look for the start angle again as well. */
static void center_save(void)
{
    u32 angle = sensor;

    flash_open();
    erase(CENTER);
    erase(START_ANGLE);
    put(CENTER, angle);
    put(CENTER + 4u, CENTER_KEY);
    FLASH_CR = 0x80u;
    restart();
}

/* ---- messages ---- */

static u32 sum16(const u8 *b, u32 n)
{
    u32 sum = 0;

    while (n--)
        sum += *b++;
    return sum & 0xFFFFu;
}

static u32 get16(const u8 *b) { return b[0] | (u32)b[1] << 8; }

static void forward_update(void)
{
    forward[0] = 0x36u;
    forward[1] = 0x02u;
    forward[2] = 0x03u;
    DMA_CCR(1) = 0;
    DMA_CNDTR(1) = sizeof forward;
    DMA_CCR(1) = 0x91u;
}

/* One message, or several that came close together. Anything unknown ends it. */
static void hear(const u8 *m, u32 length)
{
    static u32 counter = 0x100u;

    while (length >= 3u) {
        u32 took;

        if (m[0] == 0x45u && m[1] == 0x01u && length >= 18u && sum16(m, 16) == get16(m + 16)) {
            force_settings(m);
            took = 18u;
        } else if (m[0] == 0x45u && m[1] == 0x02u && length >= 18u && sum16(m, 16) == get16(m + 16)) {
            centering = m[2];
            took = 18u;
        } else if (m[0] == 0x45u && m[1] == 0x0Fu) {
            asked = 1;
            took = 4u;
        } else if (m[0] == 0x1Eu && m[1] == 0x03u && length >= 24u) {
            if (m[2] != counter)
                force_message(m + 3);
            counter = m[2];
            answers[0] = 1;
            took = 24u;
        } else if (m[0] == 0x1Du && m[1] == 0x02u) {
            answers[1] = 1;
            took = length;
        } else if (m[0] == 0x1Bu && m[1] == 0x01u) {
            answers[2] = 1;
            took = length;
        } else if (m[0] == 0x36u && m[1] == 0x02u && m[2] == 0x03u) {
            forward_update();
            took = 3u;
        } else
            return;
        heard_at = now_ms;
        if (took >= length)
            return;
        m += took;
        length -= took;
    }
}

/* A message ends where the line goes quiet for two rounds, 0.1 ms. */
static void receive(void)
{
    static u8 message[64];
    static u32 last, since;
    u32 head = (RX - DMA2_(1u, 4u)) & (RX - 1u), n;

    if (head != last) {
        last = head;
        since = rounds;
    } else if (head != tail && rounds - since >= 2u) {
        for (n = 0; tail != head; tail = (tail + 1u) & (RX - 1u))
            if (n < sizeof message)
                message[n++] = rx[tail];
        hear(message, n);
    }
}

static void panel_receive(void)
{
    u32 head = (sizeof panel_rx - DMA_CNDTR(8)) & 0xFFu, i;
    u8 m[10];

    while (((head - panel_tail) & 0xFFu) >= sizeof m) {
        for (i = 0; i < sizeof m; i++)
            m[i] = panel_rx[(panel_tail + i) & 0xFFu];
        if (m[0] == 0x80u && m[1] == 0x36u && sum16(m, 8) == get16(m + 8)) {
            for (i = 0; i < sizeof panel_bits; i++)
                panel_bits[i] = m[2u + i];
            panel_at = now_ms;
            panel_tail += sizeof m;
        } else
            panel_tail++;
    }
}

static void send(u32 length)
{
    DMA2_(2u, 0u) = 0;
    DMA2_(2u, 4u) = length;
    DMA2_(2u, 0u) = 0x2091u;
    quiet_until = rounds + length / 20u + 3u; /* the main chip tells messages apart by the pause */
}

static void speak(void)
{
    static const u8 heads[3][2] = {{0x1E, 0x03}, {0x1D, 0x02}, {0x1B, 0x01}};
    static u32 told;
    u32 i, sum;
    s32 position = aligned ? travelled - zero : 0;

    if ((s32)(rounds - quiet_until) < 0)
        return;
    for (i = 0; i < 3u; i++)
        if (answers[i]) {
            answers[i] = 0;
            tx[0] = heads[i][0];
            tx[1] = heads[i][1];
            tx[2] = 0;
            send(3);
            return;
        }
    if (told == now_ms)
        return;
    told = now_ms;
    for (i = 0; i < sizeof tx; i++)
        tx[i] = 0;
    tx[0] = 0x25u;
    tx[1] = 0x01u;
    tx[2] = (u8)(aligned << 5 | (state == TURNING_IN || state == SEARCHING) << 2);
    for (i = 0; i < 4u; i++)
        tx[4u + i] = (u8)((u32)position >> 8u * i);
    for (i = 0; i < sizeof panel_bits && panel_at && now_ms - panel_at < 100u; i++)
        tx[8u + i] = panel_bits[i];
    sum = sum16(tx, 28);
    tx[28] = (u8)sum;
    tx[29] = (u8)(sum >> 8);
    send(30);
}

/* ---- once a millisecond ---- */

static s32 from_center(void)
{
    s32 center = word(CENTER + 4u) == CENTER_KEY ? (s32)(word(CENTER) & (TURN - 1u)) : 0;

    return (s32)((sensor - (u32)center + TURN / 2u) & (TURN - 1u)) - TURN / 2;
}

static float speed(void)
{
    static s32 past[8];
    static u32 at;
    s32 now = travelled, before = past[at];

    past[at] = now;
    at = (at + 1u) & 7u;
    return (float)(now - before) * (6.2831853f / (float)TURN / 0.008f);
}

static void step(void)
{
    float moving = speed();
    u32 warmth = 0, i;
    s32 away = from_center();

    state_ms++;
    if (faults & SENSOR)
        aligned = 0;
    switch (state) {
    case IDLE:
        if (!asked || faults)
            break;
        state_ms = 0;
        if (word(START_ANGLE) == START_KEY) {
            start_angle = (s32)(word(START_ANGLE + 4u) & (TURN - 1u));
            push = 0;
            state = SEARCHING;
        } else
            state = TURNING_IN;
        break;
    case TURNING_IN:                  /* the very first time: see where the magnets point */
        if (state_ms < TURN_IN_MS || faults)
            break;
        start_save(sensor);
        break;
    case SEARCHING:                   /* the shorter way, unlike stock, which always turns one way */
        push = away > 0 ? -SEARCH_PUSH : SEARCH_PUSH;
        if (faults || away > CLOSE || away < -CLOSE)
            break;
        zero = travelled - away;
        wanted = 0;
        aligned = 1;
        force_ready();
        state = RUNNING;
        break;
    case RUNNING:
        for (i = 0; i < 20u; i++)
            warmth += heat[i];
        wanted = force_step(travelled - zero, moving, centering ? ~0u : now_ms - heard_at, warmth / 20u);
        if (centering == 2u && !faults)
            center_save();
        break;
    default:
        break;
    }
    if (REG32(0x40007004u) & 4u) {    /* the chip's own supply sags */
        TIM_CCER(TIM1) = 0x1000u;
        restart();
    }
}

int main(void)
{
    u32 last = 0;

    IWDG_KR = 0x5555u; /* 200 ms */
    IWDG_PR = 3u;
    IWDG_RLR = 249u;
    kick();
    IWDG_KR = 0xCCCCu;
    clocks();
    pins();
    analog();
    timers();
    converters();
    links();
    pole_pairs = word(0x08005000u) == 0x11224455u ? 10u : 5u;
    REG32(0xE000E100u) = 1u << 18; /* the only interrupt: the converters are done */
    TIM_CR1(TIM1) = 0x21u;
    __asm volatile("cpsie i");

    for (;;) {
        receive();
        panel_receive();
        speak();
        if (rounds - last < ROUNDS_PER_MS)
            continue;
        last += ROUNDS_PER_MS;
        now_ms++;
        kick();                       /* only reached while the fast loop counts */
        step();
    }
}
