/*
 * A USB device with one HID controller, for the rim and the pedals. Endpoint 0 answers the computer's requests, endpoint 1
 * sends the controls and receives commands. Everything is polled. The chips' USB part is the one the public manual of the
 * STM32F103 describes; requests are from the USB 2.0 and HID 1.11 specifications.
 */
#include "plug.h"

static const char maker[] = "OpenVelocity";

#define HID_AT 18u
static const u8 config_start[41] = {
    9, 2, 41, 0, 1, 1, 0, 0x80, 250, /* one interface, 500 mA: the rim has twenty lights */
    9, 4, 0, 0, 2, 3, 0, 0, 0,
    9, 0x21, 0x11, 0x01, 0, 1, 0x22, 0, 0, /* the length of the report description follows */
    7, 5, 0x81, 3, 64, 0, 4,
    7, 5, 0x01, 3, 64, 0, 4,
};
static u8 config[sizeof config_start];

#define EP0_TX 0x040u /* places in the USB part's own memory */
#define EP0_RX 0x080u
#define EP1_TX 0x0C0u
#define EP1_RX 0x100u

#define STALL 1u
#define NAK 2u
#define VALID 3u

static u8 configured, new_address, sending, incoming, idle;
static const u8 *reply;
static u32 reply_left;
static u8 reply_short;
static u8 text[64], packet[64];
static u8 held[16], told[16], held_length, changed; /* the controls now, and as the computer knows them */
static u8 answer_report[64], answer_length;

/* These registers mix plain bits, bits that flip where a 1 is written, and bits that only clear. */
static void ep_state(u32 n, u32 mask, u32 want)
{
    u32 now = USB_EP(n);

    USB_EP(n) = (now & 0x070Fu) | 0x8080u | ((now ^ want) & mask);
}

static void ep_tx(u32 n, u32 state) { ep_state(n, 0x0030u, state << 4); }
static void ep_rx(u32 n, u32 state) { ep_state(n, 0x3000u, state << 12); }

static void copy_out(u32 at, const u8 *from, u32 length)
{
    u32 i;

    for (i = 0; i < length; i += 2)
        USB_PMA(at + i) = from[i] | (i + 1 < length ? (u32)from[i + 1] << 8 : 0u);
}

static u32 copy_in(u32 n, u32 at)
{
    u32 length = USB_PMA(n * 8u + 6u) & 0x3FFu, i;

    if (length > sizeof packet)
        length = sizeof packet;
    for (i = 0; i < length; i++)
        packet[i] = (u8)(USB_PMA(at + (i & ~1u)) >> (i & 1u ? 8 : 0));
    return length;
}

static void answer_more(void)
{
    u32 length = reply_left > 64u ? 64u : reply_left;

    copy_out(EP0_TX, reply, length);
    USB_PMA(2) = length;
    reply += length;
    reply_left -= length;
    if (length < 64u)
        reply_short = 0;
    ep_tx(0, VALID);
}

static int answer(const void *data, u32 length, u32 asked)
{
    reply = data;
    reply_short = length < asked;
    reply_left = length < asked ? length : asked;
    answer_more();
    return 1;
}

static void bus_reset(void)
{
    u32 i;

    configured = new_address = sending = incoming = idle = reply_short = 0;
    reply_left = 0;
    USB_BTABLE = 0;
    for (i = 0; i < 2; i++) {
        u32 now = USB_EP(i);

        USB_PMA(8 * i) = i ? EP1_TX : EP0_TX;
        USB_PMA(8 * i + 2) = 0;
        USB_PMA(8 * i + 4) = i ? EP1_RX : EP0_RX;
        USB_PMA(8 * i + 6) = 0x8400u; /* 64 bytes */
        USB_EP(i) = (i ? 0x0601u : 0x0200u) | (now & 0x4040u) | ((now ^ (i ? 0x0000u : 0x3020u)) & 0x3030u);
    }
    USB_DADDR = 0x80u;
}

static int descriptor(u32 kind, u32 index, u32 asked)
{
    static const u8 languages[4] = {4, 3, 0x09, 0x04};
    const char *from;
    u32 i;

    if (kind == 1)
        return answer(plug_device, sizeof plug_device, asked);
    if (kind == 2)
        return answer(config, sizeof config, asked);
    if (kind == 0x21)
        return answer(config + HID_AT, 9, asked);
    if (kind == 0x22)
        return answer(plug_report, plug_report_size, asked);
    if (kind != 3 || index > 2)
        return 0;
    if (!index)
        return answer(languages, 4, asked);
    from = index == 1 ? maker : plug_name;
    for (i = 0; from[i] && 2 * i + 3 < sizeof text; i++) {
        text[2 + 2 * i] = (u8)from[i];
        text[3 + 2 * i] = 0;
    }
    text[0] = (u8)(2 + 2 * i);
    text[1] = 3;
    return answer(text, text[0], asked);
}

/* Returns whether the request makes sense to us. */
static int setup(void)
{
    u32 value = packet[2] | (u32)packet[3] << 8, index = packet[4], asked = packet[6] | (u32)packet[7] << 8, now;

    reply_left = 0;
    reply_short = 0;
    incoming = new_address = 0;
    switch ((u32)packet[0] << 8 | packet[1]) {
    case 0x8006:
    case 0x8106:
        return descriptor(value >> 8, value & 0xFFu, asked);
    case 0x0005: /* address: takes effect after this request ends */
        new_address = (u8)(0x80u | (value & 0x7Fu));
        return answer(text, 0, 0);
    case 0x0009: /* configuration */
        if (value > 1)
            return 0;
        now = USB_EP(1);
        sending = 0;
        USB_EP(1) = 0x0601u | (now & 0x4040u) | ((now ^ (value ? NAK << 4 | VALID << 12 : 0u)) & 0x3030u);
        configured = (u8)value;
        changed = 1;
        return answer(text, 0, 0);
    case 0x8008:
        text[0] = configured;
        return answer(text, 1, asked);
    case 0x8000: /* status */
    case 0x8100:
    case 0x8200:
        text[0] = text[1] = 0;
        if (packet[0] == 0x82u && (index & 15u) == 1u && configured)
            text[0] = ((USB_EP(1) >> (index & 0x80u ? 4 : 12)) & 3u) == STALL;
        return answer(text, 2, asked);
    case 0x0201: /* clear or set an endpoint's halt */
    case 0x0203:
        if (value || (index & 15u) > 1u || !configured)
            return 0;
        if (index & 15u) {
            u32 in = index & 0x80u, stop = packet[1] == 3u;

            now = USB_EP(1);
            if (in)
                sending = 0;
            USB_EP(1) = (now & 0x070Fu) | 0x8080u | (stop ? 0u : now & (in ? 0x0040u : 0x4000u)) |
                        ((now ^ (in ? (stop ? STALL : NAK) << 4 : (stop ? STALL : VALID) << 12)) & (in ? 0x0030u : 0x3000u));
        }
        return answer(text, 0, 0);
    case 0x810A:
        text[0] = 0;
        return answer(text, 1, asked);
    case 0x010B:
        return !value && !index && answer(text, 0, 0);
    case 0xA101: /* get report */
        if (value == (0x0100u | CONTROLS))
            return answer(held, held_length, asked);
        return value == (0x0300u | IDENTITY) && answer(plug_identity, IDENTITY_SIZE, asked);
    case 0x2109: /* set report */
        if (!asked || asked > sizeof packet || value >> 8 != 2u)
            return 0;
        incoming = 1;
        return 1;
    case 0x210A:
        idle = (u8)(value >> 8);
        return answer(text, 0, 0);
    case 0xA102:
        text[0] = idle;
        return answer(text, 1, asked);
    }
    return 0;
}

static void ep0_event(void)
{
    u32 now = USB_EP(0), length;

    if (now & 0x80u) { /* our packet was collected */
        USB_EP(0) = (now & 0x070Fu) | 0x8000u;
        if (new_address) {
            USB_DADDR = new_address;
            new_address = 0;
        }
        if (reply_left || reply_short)
            answer_more();
    }
    if (!(now & 0x8000u))
        return;
    length = copy_in(0, EP0_RX);
    USB_EP(0) = (USB_EP(0) & 0x070Fu) | 0x0080u;
    if (now & 0x0800u) {
        if (length != 8u || !setup())
            ep_tx(0, STALL);
    } else if (incoming) {
        incoming = 0;
        plug_command(packet, length);
        answer(text, 0, 0);
    }
    ep_rx(0, VALID);
}

/* ---- for the main program ----------------------------------------------------------- */

void plug_start(void)
{
    u32 i;

    for (i = 0; i < sizeof config; i++)
        config[i] = config_start[i];
    config[HID_AT + 7] = (u8)plug_report_size;
    config[HID_AT + 8] = (u8)(plug_report_size >> 8);
    USB_CNTR = 0;
    USB_ISTR = 0;
    bus_reset();
    plug_visible(1);
}

int plug_ready(void)
{
    return configured;
}

void plug_controls(const u8 *report, u32 length)
{
    u32 i;

    held_length = (u8)length;
    for (i = 0; i < length; i++) {
        held[i] = report[i];
        if (held[i] != told[i])
            changed = 1;
    }
}

void plug_answer(const u8 *report, u32 length)
{
    u32 i;

    for (i = 0; i < sizeof answer_report; i++)
        answer_report[i] = i < length ? report[i] : 0;
    answer_length = sizeof answer_report;
}

static void send(const u8 *report, u32 length)
{
    copy_out(EP1_TX, report, length);
    USB_PMA(10) = length;
    sending = 1;
    ep_tx(1, VALID);
}

void plug_poll(void)
{
    u32 events = USB_ISTR, length, i;

    if (events & 0x0400u) {
        USB_ISTR = (u16)~0x0400u;
        bus_reset();
        return;
    }
    if (USB_EP(0) & 0x8080u)
        ep0_event();
    if (USB_EP(1) & 0x80u) {
        USB_EP(1) = (USB_EP(1) & 0x070Fu) | 0x8000u;
        sending = 0;
    }
    if (USB_EP(1) & 0x8000u) {
        length = copy_in(1, EP1_RX);
        USB_EP(1) = (USB_EP(1) & 0x070Fu) | 0x0080u;
        ep_rx(1, VALID);
        plug_command(packet, length);
    }
    if (!configured || sending)
        return;
    if (answer_length) {
        send(answer_report, answer_length);
        answer_length = 0;
    } else if (changed) {
        for (i = 0; i < held_length; i++)
            told[i] = held[i];
        changed = 0;
        send(told, held_length);
    }
}
