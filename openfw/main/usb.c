/*
 * USB for the wheel base: one HID game controller, written from scratch.
 *
 * Endpoint 0 answers the computer's setup requests. Endpoint 1 sends control reports and
 * receives commands. Everything is polled; there are no interrupts. Register behavior is
 * from the public STM32F103 reference manual, requests from the USB 2.0 and HID 1.11 specs.
 */
#include "force.h"
#include "identity.h"
#include "settings.h"
#include "usb.h"

/* ---- descriptors, our own ----------------------------------------------------------- */

static const u8 device_descriptor[18] = {
    18, 1, 0x00, 0x02, 0, 0, 0, 64, USB_VENDOR & 0xFFu, USB_VENDOR >> 8, USB_PRODUCT & 0xFFu, USB_PRODUCT >> 8,
    VERSION_MINOR << 4 | VERSION_PATCH, VERSION_MAJOR, 1, 2, 0, 1,
};

/* The report number, then struct identity. */
static const struct {
    u8 report;
    struct identity is;
} identity = {
    IDENTITY_REPORT,
    {{'O', 'p', 'e', 'n', 'V', 'e', 'l', 'o', 'c', 'i', 't', 'y'}, 1, 1, VERSION_MAJOR, VERSION_MINOR, VERSION_PATCH,
     TEST_BUILD, SETTINGS_VERSION, 0x92, 0x01, 0, {0}},
};
_Static_assert(sizeof identity == 33, "no gap after the report number");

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
    0x85, SETTINGS_REPORT, 0x09, 0x04, 0x95, sizeof(struct settings), 0xB1, 0x02, /* settings, both ways */
    0x85, IDENTITY_REPORT, 0x09, 0x05, 0x95, sizeof(struct identity), 0xB1, 0x02, /* who we are, read-only */

    /*
     * Force feedback, from the public "Device Class Definition for PID" 1.0. The byte
     * positions are those the motor chip understands. It reads times as 16 bits.
     */
    0x05, 0x0F,
#define PHYSICAL(low, high) 0x35, low, 0x46, (high) & 0xFF, (high) >> 8
#define GROUP(usage) 0x09, usage, 0xA1, 0x02
#define END 0xC0
#define SLOT 0x09, 0x22, 0x15, 1, 0x25, EFFECTS, PHYSICAL(1, EFFECTS), 0x75, 8, 0x95, 1, 0x91, 0x02
#define CHOICE(count) 0x15, 1, 0x25, count, PHYSICAL(1, count), 0x75, 8, 0x95, 1
#define TIMES(count) 0x15, 0, 0x26, 0xFF, 0x7F, PHYSICAL(0, 0x7FFF), 0x66, 0x03, 0x10, 0x55, 0xFD, \
    0x75, 16, 0x95, count, 0x91, 0x02, 0x55, 0, 0x65, 0
#define SIGNED(count) 0x16, 0xF0, 0xD8, 0x26, 0x10, 0x27, 0x36, 0xF0, 0xD8, 0x46, 0x10, 0x27, \
    0x75, 16, 0x95, count, 0x91, 0x02
#define LEVELS(count) 0x15, 0, 0x26, 0x10, 0x27, PHYSICAL(0, 10000), 0x75, 16, 0x95, count, 0x91, 0x02
#define GAIN_BYTE 0x15, 0, 0x26, 0xFF, 0, PHYSICAL(0, 10000), 0x75, 8, 0x95, 1, 0x91, 0x02
#define TYPES 0x09, 0x26, 0x09, 0x27, 0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x09, 0x33, 0x09, 0x34, \
    0x09, 0x40, 0x09, 0x41, 0x09, 0x42, 0x09, 0x43
#define XY 0x0B, 0x01, 0, 0x0A, 0, 0x0B, 0x02, 0, 0x0A, 0 /* two instances, one per axis */

    GROUP(0x92), 0x85, 2, /* state: paused, enabled, switches, power; then playing and slot */
    0x09, 0x9F, 0x09, 0xA0, 0x09, 0xA4, 0x09, 0xA5, 0x09, 0xA6, 0x15, 0, 0x25, 1, PHYSICAL(0, 1),
    0x75, 1, 0x95, 5, 0x81, 0x02, 0x95, 3, 0x81, 0x03,
    0x09, 0x94, 0x95, 1, 0x81, 0x02,
    0x09, 0x22, 0x15, 1, 0x25, EFFECTS, PHYSICAL(1, EFFECTS), 0x75, 7, 0x81, 0x02, END,

    GROUP(0x21), 0x85, 1, SLOT, /* set effect */
    GROUP(0x25), TYPES, CHOICE(EFFECT_TYPES), 0x91, 0x00, END,
    0x09, 0x50, 0x09, 0x54, 0x09, 0x51, TIMES(3),
    0x09, 0x52, GAIN_BYTE,
    0x09, 0x53, CHOICE(8), 0x91, 0x02,
    GROUP(0x55), 0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x15, 0, 0x25, 1, PHYSICAL(0, 1), 0x75, 1, 0x95, 2, 0x91, 0x02, END,
    0x05, 0x0F, 0x09, 0x56, 0x95, 1, 0x91, 0x02, 0x95, 5, 0x91, 0x03,
    /* No unit, as in stock and in most wheels: nobody has seen Windows turn a direction in degrees into this byte (EV-388). */
    GROUP(0x57), XY, 0x65, 0, 0x55, 0xFE, 0x15, 0, 0x26, 0xFF, 0, 0x35, 0, 0x47, 0xA0, 0x8C, 0, 0,
    0x75, 8, 0x95, 2, 0x91, 0x02, 0x55, 0, 0x65, 0, END,
    GROUP(0x58), XY, 0x26, 0xFD, 0x7F, PHYSICAL(0, 0x7FFD), 0x75, 16, 0x91, 0x02, END, END,

    GROUP(0x5A), 0x85, 2, SLOT, 0x09, 0x5B, 0x09, 0x5D, LEVELS(2), 0x09, 0x5C, 0x09, 0x5E, TIMES(2), END,

    GROUP(0x5F), 0x85, 3, SLOT, /* spring, damper, inertia, friction */
    0x09, 0x23, 0x15, 0, 0x25, 1, PHYSICAL(0, 1), 0x75, 4, 0x91, 0x02,
    GROUP(0x58), XY, 0x25, 3, PHYSICAL(0, 3), 0x75, 2, 0x95, 2, 0x91, 0x02, END,
    0x09, 0x60, 0x09, 0x61, 0x09, 0x62, SIGNED(3), 0x09, 0x63, 0x09, 0x64, 0x09, 0x65, LEVELS(3), END,

    GROUP(0x6E), 0x85, 4, SLOT, 0x09, 0x70, LEVELS(1), 0x09, 0x6F, SIGNED(1), /* periodic */
    0x09, 0x71, 0x66, 0x14, 0, 0x55, 0xFE, 0x15, 0, 0x27, 0x9F, 0x8C, 0, 0, 0x35, 0, 0x47, 0x9F, 0x8C, 0, 0,
    0x91, 0x02, 0x55, 0, 0x65, 0, 0x09, 0x72, TIMES(1), END,

    GROUP(0x73), 0x85, 5, SLOT, 0x09, 0x70, SIGNED(1), END,              /* constant */
    GROUP(0x74), 0x85, 6, SLOT, 0x09, 0x75, 0x09, 0x76, SIGNED(2), END,  /* ramp */
    GROUP(0x77), 0x85, 10, SLOT,                                         /* start, solo, stop */
    GROUP(0x78), 0x09, 0x79, 0x09, 0x7A, 0x09, 0x7B, CHOICE(3), 0x91, 0x00, END,
    0x09, 0x7C, 0x15, 0, 0x26, 0xFF, 0, PHYSICAL(0, 255), 0x91, 0x02, END,
    GROUP(0x90), 0x85, 11, SLOT, END,                                    /* free */
    GROUP(0x96), 0x85, 12, 0x09, 0x97, 0x09, 0x98, 0x09, 0x99, 0x09, 0x9A, 0x09, 0x9B, 0x09, 0x9C,
    CHOICE(6), 0x91, 0x00, END,                                          /* device control */
    GROUP(0x7D), 0x85, 13, 0x09, 0x7E, GAIN_BYTE, END,                   /* overall strength */

    GROUP(0xAB), 0x85, 5, GROUP(0x25), TYPES, CHOICE(EFFECT_TYPES), 0xB1, 0x00, END, /* new effect */
    0x05, 0x01, 0x09, 0x3B, 0x15, 0, 0x26, 0xFF, 0x01, PHYSICAL(0, 511), 0x75, 10, 0xB1, 0x02,
    0x75, 6, 0xB1, 0x01, 0x05, 0x0F, END,
    GROUP(0x89), 0x85, 6, 0x09, 0x22, 0x15, 1, 0x25, EFFECTS, PHYSICAL(1, EFFECTS), 0x75, 8, 0xB1, 0x02, /* its slot; Linux counts slots from this range */
    GROUP(0x8B), 0x09, 0x8C, 0x09, 0x8D, 0x09, 0x8E, CHOICE(3), 0xB1, 0x00, END,
    0x09, 0xAC, 0x15, 0, 0x27, 0xFF, 0xFF, 0, 0, 0x35, 0, 0x47, 0xFF, 0xFF, 0, 0, 0x75, 16, 0xB1, 0x00, END,
    GROUP(0x7F), 0x85, 7, 0x09, 0x80, 0xB1, 0x02,                        /* capacity */
    0x09, 0x83, 0x26, 0xFF, 0, PHYSICAL(0, 255), 0x75, 8, 0xB1, 0x02,
    0x09, 0xA9, 0x09, 0xAA, 0x25, 1, PHYSICAL(0, 1), 0x75, 1, 0x95, 2, 0xB1, 0x02, 0x75, 6, 0x95, 1, 0xB1, 0x03, END,
    0xC0,

    /* Media keys. Computers treat this part as a separate device, so games don't see it. */
    0x05, 0x0C, 0x09, 0x01, 0xA1, 0x01, 0x85, MEDIA_REPORT, 0x15, 0, 0x25, 1, PHYSICAL(0, 1), 0x75, 1, 0x95, 6,
    0x09, 0xE9, 0x09, 0xEA, 0x09, 0xE2, 0x09, 0xCD, 0x09, 0xB5, 0x09, 0xB6, 0x81, 0x02, /* controls.h order */
    0x95, 2, 0x81, 0x03, 0xC0,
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

#define SETTINGS_LENGTH (1u + sizeof(struct settings))

/* ---- hardware ----------------------------------------------------------------------- */

#define EP0_TX 0x040u
#define EP0_RX 0x080u
#define EP1_TX 0x0C0u
#define EP1_RX 0x100u

/* values for the send (<< 4) and receive (<< 12) state of an endpoint */
#define STALL 1u
#define NAK 2u
#define VALID 3u

static u8 started, configured, suspended, new_address, idle_rate, sending;
static const u8 *reply;         /* rest of the answer endpoint 0 is sending */
static u32 reply_left;
static u8 reply_short;          /* finish with an empty packet */
static u8 text[72];             /* a string descriptor or other small answer */
static u8 packet[64];
static u8 whole[128];           /* a "set report" request, which may take several packets */
static u8 incoming, arrived;    /* its length, and how much of it is here */
static u8 incoming_feature;     /* that request is about a feature, not a plain report */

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

    configured = suspended = new_address = sending = incoming = idle_rate = 0;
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

/* enabled, with power, and the "safety" and "override" switches in their normal position */
static const u8 force_state[3] = {2, 0x1E, 0};
/* room for 13 effects of 60 bytes, all at once, managed by us */
static const u8 force_capacity[5] = {7, (EFFECTS * 60u) & 0xFFu, (EFFECTS * 60u) >> 8, EFFECTS, 3};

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
        if (value == (0x0100u | CONTROL_REPORT))
            ep0_answer(usb_current(), CONTROL_SIZE, asked);
        else if (value == (0x0100u | MEDIA_REPORT))
            ep0_answer(usb_media(), 2, asked);
        else if (value == 0x0102u)
            ep0_answer(force_state, sizeof force_state, asked);
        else if (value == 0x0306u)
            ep0_answer(usb_effect_created(), 5, asked);
        else if (value == 0x0307u)
            ep0_answer(force_capacity, sizeof force_capacity, asked);
        else if (value == (0x0300u | SETTINGS_REPORT))
            ep0_answer(usb_settings(), SETTINGS_LENGTH, asked);
        else if (value == (0x0300u | IDENTITY_REPORT)) {
            u32 i;

            for (i = 0; i < sizeof identity; i++)
                text[i] = ((const u8 *)&identity)[i];
            force_told(text + sizeof identity - FORCE_TOLD);
            ep0_answer(text, sizeof identity, asked);
        }
        else
            break;
        return;
    case 0x2109: /* HID set report: same as a report on endpoint 1 */
        if (!asked || asked > (value >> 8 == 3u ? sizeof whole : sizeof packet))
            break;
        incoming = (u8)asked;
        arrived = 0;
        incoming_feature = value >> 8 == 3u;
        return;
    case 0x210A: /* HID set idle, in steps of 4 ms */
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
        u32 length;

        if (incoming && !(now & 0x0800u) && !usb_room())
            return; /* leave it there; the computer waits */
        length = copy_in(0, EP0_RX);

        USB_EP(0) = (USB_EP(0) & 0x070Fu) | 0x0080u;
        if (now & 0x0800u) {
            if (length == 8)
                ep0_setup();
            else
                ep0_refuse();
        } else if (incoming) {
            u32 i, complete;

            for (i = 0; i < length && arrived < incoming; i++)
                whole[arrived++] = packet[i];
            complete = arrived == incoming && i == length;
            if (length == sizeof packet && arrived < incoming) {
                ep_rx(0, VALID);
                return; /* more to come */
            }
            incoming = 0;
            length = arrived;
            if (complete && incoming_feature && whole[0] == SETTINGS_REPORT) {
                if (length >= SETTINGS_LENGTH && usb_new_settings(whole))
                    ep0_answer(text, 0, 0);
                else
                    ep0_refuse(); /* tells the program on the computer that nothing changed */
            } else if (complete && !(incoming_feature && whole[0] == IDENTITY_REPORT)) {
                ep0_answer(text, 0, 0);
                if (!incoming_feature)
                    usb_received(whole, length);
                else if (whole[0] == 5 && length > 1)
                    usb_create_effect(whole[1]);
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
    if (now & 0x8000u && usb_room()) {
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
    /* Be gone for a moment, so a computer that knew the last program looks again. */
    USB_PULL_UP = 0;
    GPIO_BRR(GPIOA) = 3u << 11;
    /* Both pins stay low outputs, as stock leaves them: the USB part takes them over once it is on. */
    GPIO_CRH(GPIOA) = (GPIO_CRH(GPIOA) & ~0x000FF000u) | 0x00033000u;
    wait_ms(100);
    USB_CNTR = 1u; /* power up, stay in reset */
    wait_ms(1);
    USB_CNTR = 0;
    USB_ISTR = 0;
    bus_reset();
    started = 1;
    USB_PULL_UP = 1u; /* only now can a computer see us */
}

void usb_stop(void)
{
    configured = started = 0;
    USB_PULL_UP = 0;
    USB_CNTR = 3u;
    RCC_APB1ENR &= ~(1u << 23);
}

int usb_started(void) { return started; }
int usb_ready(void) { return configured && !suspended; }
u32 usb_idle(void) { return 4u * idle_rate; }

int usb_send(const u8 *report, u32 length)
{
    if (!usb_ready() || sending)
        return 0;
    copy_out(EP1_TX, report, length);
    USB_PMA(10) = length;
    sending = 1;
    ep_tx(1, VALID);
    return 1;
}

void usb_poll(void)
{
    u32 events = USB_ISTR;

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
    if (USB_EP(0) & 0x8080u)
        ep0_event();
    if (USB_EP(1) & 0x8080u)
        ep1_event();
}
