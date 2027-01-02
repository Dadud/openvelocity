/*
 * Our program for the pedals. SIMULATION ONLY: it has never run on a chip.
 *
 * It reads the three pedals, learns how far each one goes, applies a dead zone and a curve, and tells the wheel base
 * every 4 ms and a computer on the pedals' own USB plug whenever something changed.
 *
 * Written from the facts in docs/firmware/pedals.md. Contains no vendor code.
 *
 * Rules this program must keep:
 *  1. It never writes the loader. Stock's program does, and a power cut then leaves dead pedals.
 *  2. The message 23 01 0f 0f from the base, 64 fe 01 from a computer, and damage to this program itself all lead to
 *     the loader. That is the way back to stock.
 *  3. A new program is on trial until a computer has set it up once: only then is there a way to ask it for the loader.
 *     If that doesn't happen, or it stops, it goes back to the loader by itself.
 *  4. No interrupts, and nothing in the main loop waits. A hang trips the watchdog.
 */
#include "chip.h"
#include "curves.h"
#include "plug.h"
#include "start.h"

#define PEDALS 3u    /* 0 throttle, 1 brake, 2 clutch: PA5, PA4, PA3 */
#define ROUNDS 30u   /* readings averaged for each */
#define NOISE 20     /* a change up to this is only followed for a while after a real one */
#define FOLLOW 400u  /* ms */
#define SETTLE 100u  /* ms after the start in which a released pedal sets its range */
#define SPEAK 4u     /* ms between messages to the base */
#define SAVE 500u    /* ms after the last change of a setting */
#define DEEPEST 90u  /* percent, the largest dead zone we take */

#define SAVED 0x0800A000u
#define MARK 0x0800D000u
#define SAVED_KEY 0x11FF11FFu
#define TRIAL 0x0802F800u    /* the last page the loader empties for a new program: first start, then proven */
#define TRIAL_MS 60000u      /* a computer that looks for a driver first takes its time */

static u16 readings[ROUNDS * PEDALS];
static u16 value[PEDALS], lowest[PEDALS], highest[PEDALS], follow[PEDALS], out[PEDALS];
static u8 dead[PEDALS], shape[PEDALS]; /* percent; 0 slow start, 1 straight, 2 quick start */
static u32 save_in;                    /* ms until the settings are saved, 0: nothing to save */
static u8 rx[256], tx[12], wants_update;

/* ---- flash -------------------------------------------------------------------------- */

EARLY static void flash_wait(void)
{
    while (FLASH_SR & 1u)
        ;
}

EARLY static void flash_open(void)
{
    RCC_CR |= 1u; /* writing flash needs the internal clock */
    WATCHDOG_KICK();
    FLASH_KEYR = 0x45670123u;
    FLASH_KEYR = 0xCDEF89ABu;
    flash_wait();
    FLASH_CR = 2u; /* erase one page: the caller says which */
}

/* Leave the mark the loader looks for, and restart into it. It stays until a whole new program is there. */
EARLY static void update(void)
{
    if (*(const volatile u32 *)MARK != 1u) {
        flash_open();
        FLASH_AR = MARK;
        FLASH_CR = 0x42u;
        flash_wait();
        FLASH_CR = 1u; /* program */
        *(volatile u16 *)MARK = 1u;
        flash_wait();
        *(volatile u16 *)(MARK + 2u) = 0u;
        flash_wait();
        FLASH_CR = 0x80u; /* lock */
    }
    restart();
}

extern u32 _data_load, _data_start, _data_end;

/* Runs before anything else: build.py put a check number behind the program. If it doesn't fit, a block is missing. */
EARLY void check_program(void)
{
    const volatile u32 *at = (const volatile u32 *)0x08010000u;
    const volatile u32 *end = &_data_load + (&_data_end - &_data_start);
    u32 total = 0x811C9DC5u;

    while (at < end)
        total = (total ^ *at++) * 0x01000193u;
    if (total != *end)
        update();
}

static void trial_note(u32 at)
{
    flash_open();
    FLASH_CR = 1u;
    *(volatile u16 *)(TRIAL + at) = 0u;
    flash_wait();
    FLASH_CR = 0x80u;
}

/* Called once a millisecond, and once at the start with what caused it. */
static void trial(int start)
{
    static u32 waited;
    int crashed = start && (RCC_CSR & 3u << 28); /* the watchdog, or a fault that restarted us */

    if (start)
        RCC_CSR |= 1u << 24; /* or the loader's or the last program's trouble would count as ours */
    if (*(const volatile u16 *)(TRIAL + 2u) != 0xFFFFu)
        return;
    if (start) {
        if (*(const volatile u16 *)TRIAL == 0xFFFFu)
            trial_note(0);
        else if (crashed)
            update();
    } else if (plug_ready()) {
        trial_note(2);
    } else if (++waited > TRIAL_MS) {
        update();
    }
}

static void settings_save(void)
{
    u32 i;

    flash_open();
    FLASH_AR = SAVED;
    FLASH_CR = 0x42u;
    flash_wait();
    FLASH_CR = 1u;
    for (i = 0; i < 2u * PEDALS; i++) { /* as stock keeps them, so each program finds the other's */
        *(volatile u16 *)(SAVED + 4u + 2u * i) = i < PEDALS ? dead[PEDALS - 1u - i] : shape[2u * PEDALS - 1u - i];
        flash_wait();
    }
    for (i = 0; i < 4u; i += 2u) { /* last, so settings that were cut off don't count */
        *(volatile u16 *)(SAVED + i) = (u16)SAVED_KEY;
        flash_wait();
    }
    FLASH_CR = 0x80u;
}

/* Six bytes: dead zone of clutch, brake and throttle, then their curves. */
static void settings_take(const volatile u8 *from, u32 step)
{
    u32 i;

    for (i = 0; i < PEDALS; i++) {
        u32 percent = from[step * i], kind = from[step * (PEDALS + i)];

        dead[PEDALS - 1u - i] = (u8)(percent > DEEPEST ? DEEPEST : percent);
        shape[PEDALS - 1u - i] = (u8)(kind > 2u ? 1u : kind);
    }
}

static void settings_load(void)
{
    u32 i;

    for (i = 0; i < PEDALS; i++)
        shape[i] = 1;
    if (*(const volatile u32 *)SAVED == SAVED_KEY)
        settings_take((const volatile u8 *)(SAVED + 4u), 2);
}

static void settings_new(const u8 *from)
{
    settings_take(from, 1);
    save_in = SAVE;
}

/* ---- chip --------------------------------------------------------------------------- */

static void wait_ms(u32 ms)
{
    while (ms) {
        if (SYST_CSR & (1u << 16)) {
            WATCHDOG_KICK();
            ms--;
        }
    }
}

static void inputs_init(void)
{
    /* PA3 to PA5 to the converter, PA9 and PA10 to the base. */
    GPIO_CRL(GPIOA) = 0x44000444u;
    GPIO_CRH(GPIOA) = 0x444444B4u;
    RCC_CFGR |= 2u << 14; /* the converter at a sixth: 12 MHz, inside its limit */
    ADC1_CR1 = 1u << 8;   /* the whole list */
    ADC1_CR2 = 3u;        /* on, again and again */
    ADC1_SMPR2 = 7u << 9 | 7u << 12 | 7u << 15; /* as slow as it goes: 21 us each, 1.9 ms for all */
    ADC1_SQR1 = 2u << 20; /* three in turn */
    ADC1_SQR3 = 3u | 4u << 5 | 5u << 10;
    wait_ms(1);
    ADC1_CR2 |= 8u;
    while (ADC1_CR2 & 8u)
        ;
    ADC1_CR2 |= 4u;
    while (ADC1_CR2 & 4u)
        ;
    DMA_CPAR(1) = 0x4001244Cu;
    DMA_CMAR(1) = (u32)readings;
    DMA_CNDTR(1) = ROUNDS * PEDALS;
    DMA_CCR(1) = 0x5A1u; /* 16 bits each, round and round */
    ADC1_CR2 |= 0x100u;
    ADC1_CR2 |= 0x5E0000u;
}

static void link_init(u32 divider)
{
    USART_BRR(USART1) = divider;
    USART_CR3(USART1) = 0xC0u;
    DMA_CPAR(5) = USART1 + 4u;
    DMA_CMAR(5) = (u32)rx;
    DMA_CNDTR(5) = sizeof rx;
    DMA_CCR(5) = 0xA1u;
    DMA_CPAR(4) = USART1 + 4u;
    DMA_CMAR(4) = (u32)tx;
    DMA_CNDTR(4) = 0;
    USART_CR1(USART1) = 0x200Cu;
}

static u32 sum(const u8 *m, u32 length)
{
    u32 total = 0;

    while (length--)
        total += *m++;
    return total & 0xFFFFu;
}

/* ---- pedals ------------------------------------------------------------------------- */

static void pedals_read(u32 ms)
{
    u32 i, j;

    for (i = 0; i < PEDALS; i++) {
        const volatile u16 *from = readings + PEDALS - 1u - i;
        u32 span = i == 1u ? 1280u : 2560u, released = i == 1u ? 1280u : 768u; /* the brake is a force sensor */
        u32 total = 0, now;
        s32 moved;

        for (j = 0; j < ROUNDS; j++)
            total += from[PEDALS * j];
        now = total / ROUNDS;
        moved = (s32)now - value[i];
        if (moved > NOISE || moved < -NOISE) {
            follow[i] = FOLLOW;
            value[i] = (u16)now;
        } else if (follow[i]) {
            follow[i]--;
            value[i] = (u16)now;
        }
        /* A released pedal gives its lower end at the start, and a guess at the upper one. Both grow from there. */
        if (ms < SETTLE && value[i] < released) {
            lowest[i] = value[i];
            highest[i] = (u16)(value[i] + span);
        }
        if (value[i] < lowest[i] && value[i] > 48u)
            lowest[i] = value[i];
        else if (value[i] > highest[i] && value[i] < 4032u)
            highest[i] = value[i];
    }
}

/* 0 to 1024 from the lower to the upper end. The first two thirds of the way give one third. */
static u32 place(u32 i)
{
    s32 x = value[i], top = highest[i] - 100, low = lowest[i], middle;

    if (top > low)
        low += (top - low) * dead[i] / 100;
    low += 200;
    if (x <= low)
        return 0;
    if (x >= top)
        return 1024;
    middle = low + (top - low) * 2 / 3;
    if (x < middle)
        return (u32)((x - low) * 341 / (middle - low));
    return (u32)((x - middle) * 683 / (top - middle)) + 341u;
}

static void pedals_work_out(void)
{
    u32 i, at;

    for (i = 0; i < PEDALS; i++) {
        at = place(i);
        if (shape[i] == 1u) {
            out[i] = (u16)(at >= 1024u ? 65535u : at * 64u);
        } else {
            if (at > 1023u)
                at = 1023;
            out[i] = shape[i] == 0u ? curve_slow[at] : i == 1u ? curve_brake[at] : curve_quick[at];
        }
    }
}

/* ---- to and from the base ----------------------------------------------------------- */

static void from_base(const u8 *m, u32 length)
{
    if (length < 4u || m[0] != 0x23 || m[1] != 0x01)
        return;
    if (m[2] == 0x02 && m[3] == 0x02 && length >= 12u && sum(m, 10) == (m[10] | (u32)m[11] << 8))
        settings_new(m + 4);
    else if (m[2] == 0x0F && m[3] == 0x0F)
        wants_update = 1;
}

/* Called every millisecond. A message ends when the line has been quiet for a whole one. */
static void link_poll(void)
{
    static u8 start, seen;
    u8 m[12], head = (u8)(sizeof rx - DMA_CNDTR(5)), length, i;

    if (head != seen) {
        seen = head;
        return;
    }
    length = (u8)(head - start);
    if (!length)
        return;
    for (i = 0; i < sizeof m; i++)
        m[i] = rx[(u8)(start + i)];
    start = head;
    from_base(m, length);
}

static void put(u8 *to, u32 number)
{
    to[0] = (u8)number;
    to[1] = (u8)(number >> 8);
}

static void tell_base(void)
{
    u32 i;

    if (DMA_CNDTR(4))
        return;
    tx[0] = 0x23;
    tx[1] = 0x01;
    tx[2] = 0x04; /* stock's version 1.04, which the base and the Tuner show */
    tx[3] = 0x01;
    for (i = 0; i < PEDALS; i++)
        put(tx + 4 + 2 * i, out[i]);
    put(tx + 10, sum(tx, 10));
    DMA_CCR(4) = 0;
    DMA_CNDTR(4) = sizeof tx;
    DMA_CCR(4) = 0x91u;
}

/* ---- the pedals' own USB plug ------------------------------------------------------- */

/* 1209:0003 is reserved for private testing by pid.codes. It must never ship. */
const u8 plug_device[18] = {18, 1, 0, 2, 0, 0, 0, 64, 0x09, 0x12, 0x03, 0x00, 0x13, 0x00, 1, 2, 0, 1};
/* Board 3 is the pedals. Compared with stock's 1.04. */
const u8 plug_identity[IDENTITY_SIZE] = {
    IDENTITY, 'O', 'p', 'e', 'n', 'V', 'e', 'l', 'o', 'c', 'i', 't', 'y', 1, 3, 0, 1, 3, 1, 0, 0x04, 0x01,
};
const char plug_name[] = "OpenVelocity pedals (test build)";
const u8 plug_report[] = {
    0x05, 0x01, 0x09, 0x04, 0xA1, 0x01, 0x85, CONTROLS,                         /* a joystick */
    0x75, 0x08, 0x95, 0x01, 0x81, 0x03,                                         /* one spare byte */
    0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x15, 0x00, 0x27, 0xFF, 0xFF, 0x00, 0x00, /* throttle, brake, clutch */
    0x75, 0x10, 0x95, 0x03, 0x81, 0x02,
    0x06, 0x00, 0xFF, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x3F,                 /* commands and answers */
    0x85, COMMAND, 0x09, 0x01, 0x81, 0x02, 0x09, 0x02, 0x91, 0x02,
    0x85, IDENTITY, 0x09, 0x03, 0x95, 0x20, 0xB1, 0x02,
    0xC0,
};
const u32 plug_report_size = sizeof plug_report;

void plug_visible(int yes)
{
    USB_PULL_UP = yes ? 1u : 0u;
}

/* The same commands as stock's. */
void plug_command(const u8 *m, u32 length)
{
    u8 answer[9] = {COMMAND};
    u32 i;

    if (length < 3u || m[0] != COMMAND)
        return;
    if (m[1] == 0xFE && m[2] == 0x01) {
        wants_update = 1;
    } else if (m[1] == 0x41 && m[2] == 0xE0 && length >= 9u) {
        settings_new(m + 3);
    } else if (m[1] == 0x81 && (m[2] == 0x01 || m[2] == 0xE0)) {
        answer[1] = 0x81;
        answer[2] = m[2];
        if (m[2] == 0x01) {
            answer[3] = 0x04; /* as in the message to the base */
            answer[4] = 0x01;
        } else {
            for (i = 0; i < PEDALS; i++) {
                answer[3 + i] = dead[PEDALS - 1u - i];
                answer[6 + i] = shape[PEDALS - 1u - i];
            }
        }
        plug_answer(answer, sizeof answer);
    }
}

static void plug_init(void)
{
    plug_visible(0);
    /* Both wires low for a moment, so a computer that knew the last program looks again. */
    GPIO_BRR(GPIOA) = 3u << 11;
    GPIO_CRH(GPIOA) = (GPIO_CRH(GPIOA) & ~0x000FF000u) | 0x00033000u;
    wait_ms(100);
    USB_CNTR = 1u; /* power up, stay in reset */
    wait_ms(1);
    plug_start();
}

static void tell_computer(void)
{
    u8 report[8] = {CONTROLS};
    u32 i;

    for (i = 0; i < PEDALS; i++)
        put(report + 2 + 2 * i, out[i]);
    plug_controls(report, sizeof report);
}

int main(void)
{
    u32 ms = 0, speak = 0, leave = 0;
    int crystal;

    RCC_AHBENR |= 1u; /* DMA: quiet() stops what the loader may have left running */
    watchdog_init();
    quiet();
    crystal = clock_init();
    RCC_APB2ENR = 1u << 14 | 1u << 9 | 1u << 2 | 1u; /* serial port 1, converter 1, port A */
    RCC_APB1ENR = 1u << 23;                          /* USB */
    SYST_RVR = (crystal ? 72000u : 64000u) - 1u;
    SYST_CVR = 0;
    SYST_CSR = 5u;

    trial(1);
    settings_load();
    inputs_init();
    link_init(crystal ? 78u : 69u); /* 72 or 64 MHz / 921600 */
    plug_init();
    for (speak = 0; speak < PEDALS; speak++)
        lowest[speak] = 4095;
    speak = 0;

    for (;;) {
        plug_poll();
        if (!(SYST_CSR & (1u << 16)))
            continue;
        /* once a millisecond */
        WATCHDOG_KICK();
        trial(0);
        pedals_read(ms);
        if (ms < SETTLE)
            ms++;
        pedals_work_out();
        tell_computer();
        link_poll();
        if (++speak >= SPEAK) {
            speak = 0;
            tell_base();
        }
        if (save_in && !--save_in)
            settings_save();
        if (wants_update && ++leave > 50u) /* the computer still gets its confirmation */
            update();
    }
}
