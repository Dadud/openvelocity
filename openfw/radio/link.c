/*
 * The 2.4 GHz link to the rim: one fixed channel, 1 Mbit/s, packets framed as in Bluetooth LE. The rim speaks
 * every 5 ms, and the radio answers each of its packets by itself.
 *
 * What the undocumented radio registers do comes from the iSLER project, which found it out for the public:
 * https://github.com/cnlohr/ch32fun, extralibs/iSLER.h, commit d9e1565f. Parts of this file follow that code.
 *
 *   MIT License. Copyright (c) 2023-2024 CNLohr <lohr85@gmail.com>, et. al.
 *   The full text, which also covers this file, is in iSLER-LICENSE.txt beside it.
 *
 * NOT TRIED ON A REAL CHIP. What no simulation can settle is listed in docs/firmware/own-radio.md.
 */
#include "link.h"

#define BB(n) R32(0x4000C100 + 4 * (n)) /* digital part */
#define LL(n) R32(0x4000C200 + 4 * (n)) /* packets, timers, interrupts */
#define RF(n) R32(0x4000D000 + 4 * (n)) /* analog part */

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

#define MODE_TUNE 0xDDu
#define MODE_RECEIVE 0xD9u
#define MODE_IDLE 0x80u
#define POWER 0x12u /* 0 dBm, and no reason to go higher: the rim sits on the base */

static u32 heard_buffer[68]; /* the radio writes here: type, length, data, and a few bytes of its own */
static u32 answer_buffer[8]; /* type, length, 20 bytes */
static u8 kept[PACKET];
static volatile u8 kept_length, turn;
static u32 since;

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

static void listen(void)
{
    stop();
    turn = 0;
    mode(MODE_RECEIVE);
    DO = RECEIVE;
}

void link_start(u32 rim)
{
    u32 first = rim & 0xFFu, last = rim >> 24, address;

    /* Both sides work the address and channel out of the rim's chip number (EV-251, EV-358). */
    address = 0x71000000u | (rim >> 16 & 0xFFu) << 15 | (rim >> 8 & 0xFFu) << 7 | (first + last) >> 1;

    answer_buffer[0] = ANSWER << 8 | 0xFFu;
    ASKS = 0xF00Fu;
    RECEIVE_TO = (u32)heard_buffer;
    SEND_FROM = (u32)answer_buffer;
    STATUS = 0xFFFFFFFFu;
    RF(10) = 0x480u;
    BB(0) |= 0x10800000u;
    BB(13) = 0x1D0u;
    BB(11) = (0x80010E78u & ~0x7E000000u) | POWER << 25;
    tune();

    RF(11) &= ~2u;
    BB(0) = (BB(0) & ~0xF07Fu) | 0x1000u | address % 24u; /* 1 Mbit/s, the channel, scrambled as Bluetooth is */
    BB(1) = 0x555555u;
    BB(2) = address;
    BB(4) = 0x3722D0u;
    BB(5) = 0x8101901u;
    BB(6) = 0x31624u;
    BB(8) = 0x90083u;
    BB(9) = 0x1006310u;
    BB(10) = 0x28BEu;
    AUTO |= 1u; /* after a packet, answer without being told */
    ENABLE(IRQ_RADIO) = 1u << IRQ_RADIO;
    listen();
}

void link_interrupt(void)
{
    u32 what = STATUS, i, length;
    const u8 *heard = (const u8 *)heard_buffer;

    STATUS = what;
    if (what & RECEIVE && !turn) {
        length = heard[1];
        if (length && length <= PACKET) {
            for (i = 0; i < length; i++)
                kept[i] = heard[2 + i];
            kept_length = (u8)length;
        }
        turn = 1; /* the answer is on its way out */
    }
    if (what & SEND)
        turn = 2;
}

u32 link_received(u8 *packet)
{
    u32 was = pause_interrupts(), i, length = kept_length;

    for (i = 0; i < length; i++)
        packet[i] = kept[i];
    kept_length = 0;
    resume_interrupts(was);
    return length;
}

void link_answer(const u8 *data, u32 length)
{
    u8 *to = (u8 *)answer_buffer + 2;
    u32 i;

    for (i = 0; i < ANSWER && i < length; i++)
        to[i] = data[i];
}

void link_poll(u32 ticks)
{
    static u8 before;

    if (turn != before) {
        before = turn;
        since = ticks;
    }
    /* At once after the answer. And should the end of an answer never be reported, 2 to 3 ticks after the packet. */
    if (turn == 2 || (turn == 1 && ticks - since > 2u)) {
        listen();
        before = 0;
    }
}
