/*
 * The 2.4 GHz link between base and rim: one fixed channel, 1 Mbit/s, packets framed as in Bluetooth LE.
 *
 * What the undocumented radio registers do comes from the iSLER project, which found it out for the public:
 * https://github.com/cnlohr/ch32fun, extralibs/iSLER.h, commit d9e1565f. Parts of this file follow that code.
 *
 *   MIT License. Copyright (c) 2023-2024 CNLohr <lohr85@gmail.com>, et. al.
 *   The full text, which also covers this file, is in iSLER-LICENSE.txt beside it.
 *
 * NOT TRIED ON A REAL CHIP. What no simulation can settle is listed in docs/firmware/own-radio.md.
 */
#include "air.h"

#ifdef CH32V208
#define AT 0x40024000u
#define MODE_TUNE 0x5Du
#define MODE_RECEIVE 0x59u
#define MODE_SEND 0x5Au
#define MODE_IDLE 0u
#define SENDER 0x80010EC8u
#define SPEED 0x3222D0u
#else /* CH58x */
#define AT 0x4000C000u
#define MODE_TUNE 0xDDu
#define MODE_RECEIVE 0xD9u
#define MODE_SEND 0xDAu
#define MODE_IDLE 0x80u
#define SENDER 0x80010E78u
#define SPEED 0x3722D0u
#endif

#define BB(n) R32(AT + 0x100 + 4 * (n))  /* digital part */
#define LL(n) R32(AT + 0x200 + 4 * (n))  /* packets, timers, interrupts */
#define RF(n) R32(AT + 0x1000 + 4 * (n)) /* analog part */

#define DO LL(0)
#define AUTO LL(1)
#define STATUS LL(2)
#define ASKS LL(3)
#define MODE LL(20)
#define COUNTDOWN LL(25) /* 2 MHz */
#define SEND_FROM LL(28)
#define RECEIVE_TO LL(29)

#define RECEIVE 1u
#define SEND 2u
#define STOP 8u

#define POWER 0x12u /* 0 dBm, and no reason to go higher: the rim sits on the base */

static void mode(u32 what)
{
    if (what) {
        BB(0) = (BB(0) & ~0x180u) | 0x100u;
        RF(2) |= 0x330000u;
    } else {
        BB(0) = (BB(0) & ~0x180u) | 0x80u;
        RF(2) &= ~0x320000u;
    }
    MODE = what ? what : MODE_IDLE;
}

/* Where the transmitter settles at one of Bluetooth's 40 channels, counted upward from 2402 MHz. */
static s32 settle(u32 place)
{
    RF(1) &= ~1u;
    RF(14) = (RF(14) & ~0x1FF00u) | (0xBF00u + (place << 8));
    RF(1) |= 1u;
    COUNTDOWN = 8000;
    while ((RF(36) & 0x6000000u) != 0x6000000u && COUNTDOWN)
        ;
    return (s32)(RF(36) & 0x3Fu);
}

static void tune(void)
{
    s32 low, middle, high, step;
    u32 i, j, word, middle_gain;

    mode(MODE_TUNE);
    /* transmitter: measure both ends and the middle of the band, and fill in what lies between */
    RF(1) &= ~0x100u;
    RF(10) &= ~0x1000u;
    RF(11) &= ~0x10u;
    RF(2) |= 0x20000u;
    RF(1) |= 0x10u;
    low = settle(0);
    high = settle(39);
    middle = settle(20);
    middle_gain = (RF(37) >> 10) & 0x7Fu;
    for (i = 0; i < 10; i++) {
        word = 0;
        for (j = 0; j < 4; j++) {
            s32 at = (s32)(4 * i + j) - 20;
            step = at < 0 ? (low - middle) * -at / 20 : (middle - high) * at / 20;
            word |= ((u32)step & 15u) * 0x11u << (8 * j);
        }
        RF(40 + i) = word;
    }
    RF(1) &= ~0x11u;
    RF(10) |= 0x1000u;
    RF(11) |= 0x10u;
    RF(14) = (RF(14) & 0x80FFFFC0u) | middle_gain << 24 | (u32)middle;
    RF(1) |= 0x100u;

    /* receiver: its filter sets itself, and the result has to be copied */
    RF(20) &= ~0x10000u;
    RF(2) |= 0x200000u;
    RF(3) |= 0x10u;
    RF(1) |= 0x1000u;
    COUNTDOWN = 100;
    while (COUNTDOWN && (RF(39) & 0x100u))
        ;
    RF(20) = (RF(20) & ~0x1Fu) | 0x10000u | (RF(39) & 0x1Fu);
    RF(2) &= ~0x200000u;
    RF(22) &= ~0x10000u;
    RF(2) |= 0x10000u;
    RF(3) |= 0x100u;
    RF(1) = (RF(1) & ~0x10000u) | 0x100000u;
    mode(0);
}

static void stop(void)
{
    mode(0);
    if (DO & (RECEIVE | SEND)) {
        MODE &= ~7u;
        DO |= STOP;
    }
}

void air_listen(void)
{
    stop();
    mode(MODE_RECEIVE);
    DO = RECEIVE;
}

void air_send(void)
{
    stop();
    mode(MODE_SEND);
    COUNTDOWN = 200; /* 0.1 ms for the transmitter to settle. The sign that it has is only known for another chip */
    while (COUNTDOWN)
        ;
    BB(0) |= 0x800000u;
    BB(11) &= ~3u;
    DO = SEND;
}

void air_start(u32 rim, u32 *heard, const u32 *to_send)
{
    u32 first = rim & 0xFFu, last = rim >> 24, address;

    /* Both sides work the address and channel out of the rim's chip number (EV-251, EV-358). */
    address = 0x71000000u | (rim >> 16 & 0xFFu) << 15 | (rim >> 8 & 0xFFu) << 7 | (first + last) >> 1;

    ASKS = 0xF00Fu;
    RECEIVE_TO = (u32)heard;
    SEND_FROM = (u32)to_send;
    STATUS = 0xFFFFFFFFu;
    RF(10) = 0x480u;
    BB(0) |= 0x10800000u;
    BB(13) = 0x1D0u;
    BB(11) = (SENDER & ~0x7E000000u) | POWER << 25;
    tune();

    RF(11) &= ~2u;
    BB(0) = (BB(0) & ~0xF07Fu) | 0x1000u | address % 24u; /* 1 Mbit/s, the channel, scrambled as Bluetooth is */
    BB(1) = 0x555555u;
    BB(2) = address;
    BB(4) = SPEED;
    BB(5) = 0x8101901u;
    BB(6) = 0x31624u;
    BB(8) = 0x90083u;
    BB(9) = 0x1006310u;
    BB(10) = 0x28BEu;
    AUTO |= 1u; /* turn round without being told */
}

u32 air_news(void)
{
    u32 what = STATUS;

    STATUS = what;
    return what;
}

u32 air_length(const u32 *heard)
{
    const u8 *at = (const u8 *)heard;
    u32 length = at[1];

    if (length > PACKET)
        return 0;
#ifdef CH32V208
    if (at[length + 5] & 0x10u) /* the radio's own check failed. Where the other chip says so isn't known */
        return 0;
#endif
    return length;
}
