/*
 * Our program for the base's radio chip, a WCH CH58x. SIMULATION ONLY: it has never run on a chip.
 *
 * It gathers the rim, pedals, panel and accessories, and sends the main chip one 55-byte message at every rim
 * packet, or every 6.25 ms without one. It carries light colors and a few messages the other way.
 *
 * Written from the facts in docs/firmware/part1-radio.md. Contains no vendor code.
 * What stock's program does and this one doesn't is listed in docs/firmware/own-radio.md.
 */
#include "link.h"

#define TICK_US 625u
#define EVERY 10u   /* ticks between messages without a rim */
#define FORGET 200u /* messages until a silent part becomes zeros */
#define LINE 80u    /* the longest message we keep */
#define LONG 64u    /* accessories get their messages filled up to this */
#define SIZE 55u

#define RIM 0u
#define PEDALS 21u
#define PANEL 33u
#define STATE 43u
#define OTHERS 45u /* 4 bytes of port 2's accessory, then port 0's, then both types */

#define MAIN 1u /* serial port numbers */
#define PANEL_PORT 3u

static const u8 IRQ[4] = {IRQ_UART0, IRQ_UART1, IRQ_UART2, IRQ_UART3};

struct line {
    volatile u8 in[LINE], length;  /* being received */
    u8 whole[LINE];                /* received, until handled */
    volatile u8 ready;
    u8 out[256];
    volatile u8 head, tail;
};

static struct line lines[4];
static volatile u32 ticks;
static u8 message[SIZE];
static u8 rim_age, pedals_age;
static u8 present[4], age[4]; /* what is plugged into a port spoke lately */
static u8 updating;           /* an accessory said it is in its own update mode: leave it alone */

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

static u32 sum(const u8 *data, u32 length)
{
    u32 total = 0;
    while (length--)
        total += *data++;
    return total & 0xFFFFu;
}

static int sums(const u8 *data, u32 length)
{
    return sum(data, length) == (u32)(data[length] | data[length + 1] << 8);
}

/* -- chip ----------------------------------------------------------------------------------------------- */

static void unlock(void)
{
    SAFE = 0x57;
    SAFE = 0xA8;
    __asm__ volatile("nop; nop");
}

static void watchdog(void)
{
    WATCHDOG_COUNT = 0;
}

static void clock_init(void)
{
    u32 wait;

    if (!(CLOCK_POWER & 0x10u)) {
        unlock();
        CLOCK_POWER |= 0x10u;
        for (wait = 0; wait < 4000u; wait++)
            __asm__ volatile("nop");
    }
    unlock();
    FLASH_SPEED = 2; /* slow enough for the clock that follows */
    unlock();
    CLOCK = 0x46; /* 480 MHz / 6 */
    __asm__ volatile("nop; nop; nop; nop");
    unlock();
    RESET_CONTROL |= 2u; /* restart when nobody clears the count: 256 * 131072 / 80 MHz = 0.42 s */
    SAFE = 0;
    watchdog();
}

static void pin_pair(u32 port, u32 send, u32 receive)
{
    PIN_SET(port) |= send;
    PIN_STRONG(port) &= ~(send | receive);
    PIN_PULL_UP(port) |= receive;
    PIN_OUT(port) = (PIN_OUT(port) & ~receive) | send;
}

static void ports_init(void)
{
    u32 n;

    pin_pair(0, 1u << 9, 1u << 8);
    pin_pair(1, 1u << 7 | 1u << 23 | 1u << 21, 1u << 4 | 1u << 22 | 1u << 20);
    PINS_MOVED |= 0xC0u;
    for (n = 0; n < 4; n++) {
        UART_PRESCALE(n) = 1;
        UART_DIVISOR(n) = 11; /* 909,090 baud, 1.4% under 921,600, as stock has it */
        UART_FIFO(n) = 0xC7u; /* on, emptied, interrupt at 7 of 8 */
        UART_LINE(n) = 3;
        UART_ASKS(n) = 0x41u; /* pin on, tell what arrives */
        UART_CONTROL(n) = 8;
        ENABLE(IRQ[n]) = 1u << (IRQ[n] & 31u);
    }
}

/* -- serial ports --------------------------------------------------------------------------------------- */

static void fill(u32 n)
{
    struct line *l = &lines[n];

    while (l->tail != l->head && UART_WAITING(n) < 8u) {
        UART_DATA(n) = l->out[l->tail];
        l->tail++;
    }
    if (l->tail == l->head)
        UART_ASKS(n) &= (u8)~2u;
}

static void port_interrupt(u32 n)
{
    struct line *l = &lines[n];
    u32 why = UART_WHY(n) & 15u, count, i;

    if (why == 4u || why == 12u) {
        count = UART_HEARD(n);
        if (why == 4u && count)
            count--; /* leave one, so the pause at the end is told too */
        while (count--) {
            u8 byte = UART_DATA(n);
            if (l->length < LINE)
                l->in[l->length++] = byte;
        }
        if (why == 12u) {
            if (!l->ready) { /* otherwise the last one is still being handled, and this one is lost */
                for (i = 0; i < l->length; i++)
                    l->whole[i] = l->in[i];
                l->ready = l->length;
            }
            l->length = 0;
        }
    } else if (why == 2u) {
        fill(n);
    } else if (why == 6u) {
        (void)UART_STATE(n);
    }
}

void port0_interrupt(void) INTERRUPT;
void port1_interrupt(void) INTERRUPT;
void port2_interrupt(void) INTERRUPT;
void port3_interrupt(void) INTERRUPT;
void timer_interrupt(void) INTERRUPT;
void port0_interrupt(void) { port_interrupt(0); }
void port1_interrupt(void) { port_interrupt(1); }
void port2_interrupt(void) { port_interrupt(2); }
void port3_interrupt(void) { port_interrupt(3); }

void timer_interrupt(void)
{
    TIMER_FLAGS = 1;
    ticks++;
}

/* A whole message or nothing: half a one would only confuse the other side. */
static void send(u32 n, const u8 *data, u32 length)
{
    struct line *l = &lines[n];
    u32 was, i;

    if (255u - (u8)(l->head - l->tail) < length)
        return;
    for (i = 0; i < length; i++)
        l->out[(u8)(l->head + i)] = data[i];
    was = pause_interrupts();
    l->head = (u8)(l->head + length);
    fill(n);
    if (l->tail != l->head)
        UART_ASKS(n) |= 2u;
    resume_interrupts(was);
}

/* -- what arrives --------------------------------------------------------------------------------------- */

static int is_pedals(const u8 *m)
{
    return m[0] == 0x23 && (m[1] & 0xEFu) == 0x01;
}

/* Pedals, panel or an accessory, on any of the three ports. */
static void from_outside(u32 n, const u8 *m, u32 length)
{
    u8 *place = message + OTHERS + (n ? 0 : 4);

    if (is_pedals(m)) {
        if (length >= 12u && sums(m, 10)) {
            memcpy(message + PEDALS, m, 12);
            pedals_age = 0;
        }
        return;
    }
    if (m[0] == 0x80 && m[1] == 0x36) {
        if (length < 10u)
            return;
        if (sums(m, 8))
            memcpy(message + PANEL, m, 10);
    } else if (n != PANEL_PORT && m[0] == 0x24 && m[1] == 0x20 && length >= 6u) {
        memcpy(place, m + 2, 4);
        message[OTHERS + 8 + (n ? 0 : 1)] = 2;
    } else if (n != PANEL_PORT && m[0] == 0x24 && m[1] == 0x99) {
        message[OTHERS + 8 + (n ? 0 : 1)] = 2;
        updating = 1;
        return;
    } else {
        return;
    }
    present[n] = 1;
    age[n] = 0;
}

/* The rim's light colors also go to the panel and to accessories, in the form each knows. */
static void share_color(const u8 *color)
{
    u8 text[LONG], n;
    u32 i, total;

    if (updating)
        return;
    for (n = 0; n < 4; n++) {
        if (n == MAIN || !present[n])
            continue;
        memset(text, 0, sizeof text);
        if (n != PANEL_PORT && message[OTHERS + 8 + (n ? 0 : 1)] == 2) {
            text[0] = 0x24;
            text[1] = 0x30;
            for (i = 0; i < 3; i++)
                text[6 + i] = text[9 + i] = color[i];
            text[13] = 100;
            /* stock looks at port 2's accessory for both ports, and so do we */
            if ((message[OTHERS + 1] & 12u) != 8u)
                memcpy(text + 12, color, 3);
            send(n, text, LONG);
        } else {
            text[0] = 0x03;
            text[1] = 0x21;
            memcpy(text + 2, color, 3);
            total = sum(text, 5);
            text[5] = (u8)total;
            text[6] = (u8)(total >> 8);
            send(n, text, n == PANEL_PORT ? 7 : LONG);
        }
    }
}

static void pass_on(const u8 *m, u32 length)
{
    send(0, m, length);
    send(2, m, length);
    send(3, m, length);
}

static void from_main(const u8 *m, u32 length)
{
    if (m[0] == 0x24) {
        if (m[1] == 0x01 && length >= 8u && sums(m, 6)) {
            link_answer(m, 8); /* switch the rim off */
        } else if (m[1] == 0x0F && length >= 20u) {
            link_answer(m, 20);
            share_color(m + 4);
        }
    } else if (m[0] == 0x23 && m[1] == 0x01 && length >= 12u) {
        pass_on(m, 12);
    } else if (m[0] == 0x03 && m[1] == 0x21 && length >= 7u) {
        pass_on(m, 7);
    }
}

/* Returns whether there was a packet worth telling. */
static int from_rim(void)
{
    u8 packet[PACKET];
    u32 length = link_received(packet);

    if (!length)
        return 0;
    /* Each kind of rim has its own check. A packet that fails it is as good as none. */
    if (length >= 15u && packet[0] == 0x24 && packet[1] == 0x01) {
        if ((sum(packet, 14) & 0xFFu) != packet[14])
            return 0;
    } else if (length < 21u || packet[0] != 0x24 || packet[1] != 0x02 || !sums(packet, 19)) {
        return 0;
    }
    memset(message + RIM, 0, 21);
    memcpy(message + RIM, packet, length < 21u ? length : 21);
    rim_age = 0;
    return 1;
}

/* -- what leaves ---------------------------------------------------------------------------------------- */

static void forget(void)
{
    u32 n;

    if (pedals_age++ >= FORGET) {
        memset(message + PEDALS, 0, 12);
        pedals_age = 0;
    }
    if (rim_age++ >= FORGET) {
        memset(message + RIM, 0, 21);
        rim_age = 0;
    }
    for (n = 0; n < 4; n++) {
        if (!present[n] || age[n]++ < FORGET || (updating && n != PANEL_PORT))
            continue;
        memset(message + PANEL, 0, 10);
        if (n != PANEL_PORT)
            message[OTHERS + 8 + (n ? 0 : 1)] = 0;
        present[n] = 0;
        age[n] = 0;
    }
}

int main(void)
{
    u8 hello[LONG];
    u32 n, last;

    clock_init();
    SLEEP_CONTROL = 0; /* sleeping stops the core only */
    ports_init();
    TIMER_MODE = 2;
    TIMER_END = HZ / 1000000u * TICK_US;
    TIMER_MODE = 4;
    TIMER_ASKS = 1;
    ENABLE(IRQ_TIMER) = 1u << IRQ_TIMER;
    resume_interrupts(8);

    message[STATE] = 0x12; /* no phone app: we have no Bluetooth */
    message[STATE + 1] = 2;
    /* The rim this base was paired with. The chip keeps it outside the program, and we never write there. */
    link_start(R32(0x00070000));

    memset(hello, 0, sizeof hello);
    hello[0] = 0x24;
    hello[1] = 0x30;
    send(0, hello, LONG);
    send(2, hello, LONG);
    last = ticks;
    for (;;) {
        watchdog();
        link_poll(ticks);
        for (n = 0; n < 4; n++) {
            struct line *l = &lines[n];
            if (!l->ready)
                continue;
            if (n == MAIN)
                from_main(l->whole, l->ready);
            else
                from_outside(n, l->whole, l->ready);
            l->ready = 0;
        }
        if (from_rim() || ticks - last >= EVERY) {
            last = ticks;
            forget();
            send(MAIN, message, SIZE);
            continue;
        }
        /* Sleep until something interrupts. What came in since the checks above waits for the next tick at most. */
        __asm__ volatile("wfi");
    }
}
