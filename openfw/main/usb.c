/*
 * USB for the wheel base: one HID game controller, written from scratch.
 *
 * Endpoint 0 answers the computer's setup requests. Endpoint 1 sends control reports and
 * receives commands. Everything is polled; there are no interrupts. Register behavior is
 * from the public STM32F103 reference manual, requests from the USB 2.0 and HID 1.11 specs.
 */
#include "usb.h"

/* ---- descriptors, our own ----------------------------------------------------------- */

/*
 * 1209:0001 is the pid.codes number reserved for private testing. It must never ship:
 * a released firmware needs its own number.
 */
static const u8 device_descriptor[18] = {
    18, 1, 0x00, 0x02, 0, 0, 0, 64, 0x09, 0x12, 0x01, 0x00, 0x01, 0x00, 1, 2, 0, 1,
};

/* Same byte positions as docs/protocol/tuner-report-layouts.md, so existing readers work. */
static const u8 report_descriptor[] = {
    0x05, 0x01, 0x09, 0x04, 0xA1, 0x01, /* generic desktop, joystick, application */
    0x85, CONTROL_REPORT,
    0x16, 0x00, 0x80, 0x26, 0xFF, 0x7F, 0x75, 0x10, 0x95, 0x02, /* signed 16-bit */
    0x09, 0x30, 0x09, 0x31, 0x81, 0x02,                         /* X, Y */
    0x15, 0x00, 0x27, 0xFF, 0xFF, 0x00, 0x00, 0x95, 0x05,       /* unsigned 16-bit */
    0x09, 0x32, 0x09, 0x33, 0x09, 0x34, 0x09, 0x35, 0x09, 0x36, /* Z, Rx, Ry, Rz, slider */
    0x81, 0x02,
    0x15, 0x01, 0x25, 0x08, 0x35, 0x00, 0x46, 0x3B, 0x01, 0x65, 0x14, /* hat, 0 to 315 degrees */
    0x75, 0x08, 0x95, 0x01, 0x09, 0x39, 0x81, 0x42,
    0x45, 0x00, 0x65, 0x00,
    0x05, 0x09, 0x19, 0x01, 0x29, 0x24, 0x15, 0x00, 0x25, 0x01, /* buttons 1 to 36 */
    0x75, 0x01, 0x95, 0x24, 0x81, 0x02, 0x95, 0x04, 0x81, 0x03,
    0x06, 0x00, 0xFF, 0x09, 0x01, 0x26, 0xFF, 0x00, /* bytes 21 to 36: raw paddles and spare */
    0x75, 0x08, 0x95, 0x10, 0x81, 0x02,
    0x05, 0x09, 0x19, 0x25, 0x29, 0x7C, 0x25, 0x01, /* buttons 37 to 124 */
    0x75, 0x01, 0x95, 0x58, 0x81, 0x02,
    0x06, 0x00, 0xFF, 0x09, 0x02, 0x26, 0xFF, 0x00, /* bytes 48 to 56: rim detail */
    0x75, 0x08, 0x95, 0x09, 0x81, 0x02,
    0x85, COMMAND_REPORT, 0x09, 0x03, 0x95, 0x3F, 0x91, 0x02, /* commands */
    0xC0,
};
#define REPORT_LENGTH (sizeof report_descriptor)

#define HID_AT 18u
static const u8 config_descriptor[41] = {
    9, 2, 41, 0, 1, 1, 0, 0xC0, 1,   /* one interface, self-powered */
    9, 4, 0, 0, 2, 3, 0, 0, 0,       /* HID, two endpoints */
    9, 0x21, 0x11, 0x01, 0, 1, 0x22, REPORT_LENGTH & 0xFFu, REPORT_LENGTH >> 8,
    7, 5, 0x81, 3, 64, 0, 1,         /* to the computer, every millisecond */
    7, 5, 0x01, 3, 64, 0, 1,         /* from the computer */
};

/* The second name makes a 64-byte answer, the length USB treats specially. Tests rely on it. */
static const char *const strings[] = {"OpenVelocity", "OpenVelocity wheel (test build)"};

/* ---- hardware ----------------------------------------------------------------------- */

#define EP0_TX 0x040u
#define EP0_RX 0x080u
#define EP1_TX 0x0C0u
#define EP1_RX 0x100u

/* values for the send (<< 4) and receive (<< 12) state of an endpoint */
#define STALL 1u
#define NAK 2u
#define VALID 3u

static u8 configured, suspended, new_address, idle_rate, sending;
static const u8 *reply;         /* rest of the answer endpoint 0 is sending */
static u32 reply_left;
static u8 reply_short;          /* finish with an empty packet */
static u8 text[72];             /* a string descriptor or other small answer */
static u8 packet[64];
static u8 incoming;             /* bytes still expected in a "set report" request */

/* Endpoint registers mix plain, toggle-on-1 and clear-on-0 bits. Change only the states. */
static void ep_state(u32 n, u32 mask, u32 want)
{
    u32 now = USB_EP(n);

    USB_EP(n) = (now & 0x070Fu) | 0x8080u | ((now ^ want) & mask);
}

static void ep_tx(u32 n, u32 state) { ep_state(n, 0x0030u, state << 4); }
static void ep_rx(u32 n, u32 state) { ep_state(n, 0x3000u, state << 12); }

static void copy_out(u32 offset, const u8 *from, u32 length)
{
    u32 i;

    for (i = 0; i < length; i += 2)
        USB_PMA(offset + i) = from[i] | (i + 1 < length ? (u32)from[i + 1] << 8 : 0u);
}

static u32 copy_in(u32 n, u32 offset)
{
    u32 length = USB_PMA(n * 8u + 6u) & 0x3FFu, i;

    if (length > sizeof packet)
        length = sizeof packet;
    for (i = 0; i < length; i++)
        packet[i] = (u8)(USB_PMA(offset + (i & ~1u)) >> (i & 1u ? 8 : 0));
    return length;
}

static void ep0_send_next(void)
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

static void ep0_answer(const void *data, u32 length, u32 asked)
{
    reply = data;
    reply_short = length < asked;
    reply_left = length < asked ? length : asked;
    ep0_send_next();
}

static void ep0_refuse(void)
{
    ep_tx(0, STALL);
}

static void bus_reset(void)
{
    u32 i;

    configured = suspended = new_address = sending = incoming = 0;
    reply_left = 0;
    reply_short = 0;
    USB_BTABLE = 0;
    USB_PMA(0) = EP0_TX;
    USB_PMA(2) = 0;
    USB_PMA(4) = EP0_RX;
    USB_PMA(6) = 0x8400u; /* 64-byte buffer */
    USB_PMA(8) = EP1_TX;
    USB_PMA(10) = 0;
    USB_PMA(12) = EP1_RX;
    USB_PMA(14) = 0x8400u;
    for (i = 0; i < 2; i++) {
        u32 now = USB_EP(i);

        /* type and address, both data toggles back to 0, sending off, receiving on for 0 */
        USB_EP(i) = (i ? 0x0601u : 0x0200u) | (now & 0x4040u) |
                    ((now ^ (i ? 0x0000u : 0x3020u)) & 0x3030u);
    }
    USB_DADDR = 0x80u;
}

static void ep1_open(void)
{
    u32 now = USB_EP(1);

    sending = 0;
    USB_EP(1) = 0x0601u | (now & 0x4040u) | ((now ^ (NAK << 4 | VALID << 12)) & 0x3030u);
    configured = 1;
}

/* ---- requests ----------------------------------------------------------------------- */

static int string_answer(u32 index, u32 asked)
{
    static const u8 languages[4] = {4, 3, 0x09, 0x04};
    const char *from;
    u32 i;

    if (index == 0) {
        ep0_answer(languages, 4, asked);
        return 1;
    }
    if (index > sizeof strings / sizeof strings[0])
        return 0;
    from = strings[index - 1];
    for (i = 0; from[i] && 2u * i + 3u < sizeof text; i++) {
        text[2 + 2 * i] = (u8)from[i];
        text[3 + 2 * i] = 0;
    }
    text[0] = (u8)(2 + 2 * i);
    text[1] = 3;
    ep0_answer(text, text[0], asked);
    return 1;
}

static int descriptor_answer(u32 kind, u32 index, u32 asked)
{
    switch (kind) {
    case 1:
        ep0_answer(device_descriptor, sizeof device_descriptor, asked);
        return 1;
    case 2:
        ep0_answer(config_descriptor, sizeof config_descriptor, asked);
        return 1;
    case 3:
        return string_answer(index, asked);
    case 0x21:
        ep0_answer(config_descriptor + HID_AT, 9, asked);
        return 1;
    case 0x22:
        ep0_answer(report_descriptor, REPORT_LENGTH, asked);
        return 1;
    }
    return 0;
}

static void ep0_setup(void)
{
    u32 type = packet[0], request = packet[1];
    u32 value = packet[2] | (u32)packet[3] << 8, index = packet[4], asked = packet[6] | (u32)packet[7] << 8;

    reply_left = 0;
    reply_short = 0;
    incoming = 0;
    new_address = 0;
    switch (type << 8 | request) {
    case 0x8006: /* get descriptor */
    case 0x8106:
        if (descriptor_answer(value >> 8, value & 0xFFu, asked))
            return;
        break;
    case 0x0005: /* set address: takes effect after this request ends */
        new_address = (u8)(0x80u | (value & 0x7Fu));
        ep0_answer(text, 0, 0);
        return;
    case 0x0009: /* set configuration */
        if (value > 1)
            break;
        if (value)
            ep1_open();
        else {
            configured = 0;
            ep_state(1, 0x3030u, 0);
        }
        ep0_answer(text, 0, 0);
        return;
    case 0x8008: /* get configuration */
        text[0] = configured;
        ep0_answer(text, 1, asked);
        return;
    case 0x8000: /* get status: self-powered */
    case 0x8100:
    case 0x8200:
        text[0] = type == 0x80u;
        text[1] = 0;
        if (type == 0x82u && (index & 0xFu) == 1u && configured)
            text[0] = ((USB_EP(1) >> (index & 0x80u ? 4 : 12)) & 3u) == STALL;
        ep0_answer(text, 2, asked);
        return;
    case 0x0201: /* clear or set an endpoint's halt */
    case 0x0203:
        if (value || (index & 0xFu) > 1u || ((index & 0xFu) && !configured))
            break;
        if (index & 0xFu) {
            u32 in = index & 0x80u, mask = in ? 0x0030u : 0x3000u, toggle = in ? 0x0040u : 0x4000u;
            u32 now = USB_EP(1), want = request == 3u ? STALL : in ? NAK : VALID;

            if (in)
                sending = 0;
            USB_EP(1) = (now & 0x070Fu) | 0x8080u | (request == 1u ? now & toggle : 0u) |
                        ((now ^ (in ? want << 4 : want << 12)) & mask);
        }
        ep0_answer(text, 0, 0);
        return;
    case 0x810A: /* get interface */
        text[0] = 0;
        ep0_answer(text, 1, asked);
        return;
    case 0x010B: /* set interface: there is only one */
        if (value || index)
            break;
        ep0_answer(text, 0, 0);
        return;
    case 0xA101: /* HID get report */
        if (value != (0x0100u | CONTROL_REPORT))
            break;
        ep0_answer(usb_current(), CONTROL_SIZE, asked);
        return;
    case 0x2109: /* HID set report: same as a report on endpoint 1 */
        if (!asked || asked > sizeof packet)
            break;
        incoming = (u8)asked;
        return;
    case 0x210A: /* HID set idle: remembered; reports go out when something changes */
        idle_rate = (u8)(value >> 8);
        ep0_answer(text, 0, 0);
        return;
    case 0xA102:
        text[0] = idle_rate;
        ep0_answer(text, 1, asked);
        return;
    }
    ep0_refuse();
}

static void ep0_event(void)
{
    u32 now = USB_EP(0);

    if (now & 0x80u) { /* our packet was collected */
        USB_EP(0) = (now & 0x070Fu) | 0x8000u;
        if (new_address) {
            USB_DADDR = new_address;
            new_address = 0;
        }
        if (reply_left || reply_short)
            ep0_send_next();
    }
    if (now & 0x8000u) {
        u32 length = copy_in(0, EP0_RX);

        USB_EP(0) = (USB_EP(0) & 0x070Fu) | 0x0080u;
        if (now & 0x0800u) {
            if (length == 8)
                ep0_setup();
            else
                ep0_refuse();
        } else if (incoming) {
            u32 complete = length == incoming;

            incoming = 0;
            if (complete) {
                ep0_answer(text, 0, 0);
                usb_received(packet, length);
            } else
                ep0_refuse();
        }
        ep_rx(0, VALID);
    }
}

static void ep1_event(void)
{
    u32 now = USB_EP(1);

    if (now & 0x80u) {
        USB_EP(1) = (now & 0x070Fu) | 0x8000u;
        sending = 0;
    }
    if (now & 0x8000u) {
        u32 length = copy_in(1, EP1_RX);

        USB_EP(1) = (USB_EP(1) & 0x070Fu) | 0x0080u;
        ep_rx(1, VALID);
        if (length)
            usb_received(packet, length);
    }
}

/* ---- for the main program ----------------------------------------------------------- */

void usb_start(void)
{
    RCC_APB1ENR |= 1u << 23;
    /* Hold D+ low for a moment, so a computer that knew the last program looks again. */
    GPIO_BRR(GPIOA) = 1u << 12;
    GPIO_CRH(GPIOA) = (GPIO_CRH(GPIOA) & ~0x000FF000u) | 0x00064000u;
    wait_ms(10);
    GPIO_CRH(GPIOA) = (GPIO_CRH(GPIOA) & ~0x000FF000u) | 0x00044000u;
    USB_CNTR = 1u; /* power up, stay in reset */
    wait_ms(1);
    USB_CNTR = 0;
    USB_ISTR = 0;
    bus_reset();
}

void usb_stop(void)
{
    configured = 0;
    USB_CNTR = 3u;
    RCC_APB1ENR &= ~(1u << 23);
}

int usb_ready(void) { return configured && !suspended; }

int usb_send(const u8 *report)
{
    if (!usb_ready() || sending)
        return 0;
    copy_out(EP1_TX, report, CONTROL_SIZE);
    USB_PMA(10) = CONTROL_SIZE;
    sending = 1;
    ep_tx(1, VALID);
    return 1;
}

void usb_poll(void)
{
    u32 events = USB_ISTR, i;

    if (events & 0x0400u) {
        USB_ISTR = (u16)~0x0400u;
        USB_CNTR = 0;
        bus_reset();
        return;
    }
    if (events & 0x1000u) { /* the bus woke up */
        USB_CNTR = 0;
        USB_ISTR = (u16)~0x1000u;
        suspended = 0;
    } else if (events & 0x0800u) { /* quiet for 3 ms: unplugged or asleep */
        USB_CNTR = 8u;
        USB_ISTR = (u16)~0x0800u;
        suspended = 1;
    }
    for (i = 0; i < 4u && (events = USB_ISTR) & 0x8000u; i++) {
        if (events & 0xFu)
            ep1_event();
        else
            ep0_event();
    }
}
