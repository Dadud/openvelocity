/* The rim's own USB plug: what it says it is, and what it tells a computer. */
#include "plug.h"
#include "rim.h"

/* 1209:0002 is reserved for private testing by pid.codes. It must never ship. The base uses 0001. */
const u8 plug_device[18] = {18, 1, 0, 2, 0, 0, 0, 64, 0x09, 0x12, 0x02, 0x00, 0x12, 0x00, 1, 2, 0, 1};
/* Board 2 is the standard rim. Compared with stock's 1.92 package. */
const u8 plug_identity[IDENTITY_SIZE] = {
    IDENTITY, 'O', 'p', 'e', 'n', 'V', 'e', 'l', 'o', 'c', 'i', 't', 'y', 1, 2, 0, 1, 2, 1, 0, 0x92, 0x01,
};
const char plug_name[] = "OpenVelocity rim (test build)";
const u8 plug_report[] = {
    0x05, 0x01, 0x09, 0x05, 0xA1, 0x01, 0x85, CONTROLS,                         /* a gamepad */
    0x05, 0x09, 0x19, 0x01, 0x29, 0x18, 0x15, 0x00, 0x25, 0x01,                 /* buttons 1 to 16, dials 17 to 20 */
    0x75, 0x01, 0x95, 0x18, 0x81, 0x02,
    0x05, 0x01, 0x15, 0x01, 0x25, 0x08, 0x35, 0x00, 0x46, 0x3B, 0x01, 0x65, 0x14, /* hat, 0 to 315 degrees */
    0x75, 0x08, 0x95, 0x01, 0x09, 0x39, 0x81, 0x42, 0x45, 0x00, 0x65, 0x00,
    0x15, 0x00, 0x26, 0xFF, 0x03, 0x75, 0x10, 0x95, 0x02, 0x09, 0x32, 0x09, 0x35, 0x81, 0x02, /* paddles, 0 to 1023 */
    0x06, 0x00, 0xFF, 0x09, 0x01, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x01, 0x81, 0x03,       /* one spare byte */
    0x85, COMMAND, 0x09, 0x02, 0x95, 0x3F, 0x91, 0x02,
    0x85, IDENTITY, 0x09, 0x03, 0x95, 0x20, 0xB1, 0x02,
    0xC0,
};
const u32 plug_report_size = sizeof plug_report;

static u8 wants_update;

void plug_command(const u8 *m, u32 length)
{
    if (length >= 3u && m[0] == COMMAND && m[1] == 0xFE && m[2] == 1)
        wants_update = 1;
}

int usb_wants_update(void)
{
    return wants_update;
}

int usb_reached(void)
{
    return plug_ready();
}

void plug_visible(int yes)
{
    EXTRAS = yes ? EXTRAS | 2u : EXTRAS & ~2u;
}

void usb_start(void)
{
    RCC_APB1 |= 1u << 23;
    plug_visible(0);
    /* Both wires low for a moment, so a computer that knew the last program looks again. */
    PIN_OFF(0) = 3u << 11;
    PIN_SETUP(0, 11) = (PIN_SETUP(0, 11) & ~0x000FF000u) | 0x00033000u;
    wait_ms(20);
    USB_CNTR = 1u; /* power up, stay in reset */
    wait_ms(1);
    plug_start();
}

void usb_controls(const u8 *m)
{
    u8 now[10];

    now[0] = CONTROLS;
    now[1] = m[4];
    now[2] = m[5];
    now[3] = (u8)((m[12] - 1u < 127u) | (m[12] > 127u) << 1 | (m[13] - 1u < 127u) << 2 | (m[13] > 127u) << 3);
    now[4] = (u8)(m[7] + 1u);
    memcpy(now + 5, m + 8, 4);
    now[9] = 0;
    plug_controls(now, sizeof now);
}
