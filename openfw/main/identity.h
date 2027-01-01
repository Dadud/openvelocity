#ifndef OV_IDENTITY_H
#define OV_IDENTITY_H

#include "settings.h"

/*
 * What this program tells a computer about itself, in read-only USB feature report 0x50.
 * docs/decisions/0009-recognising-our-firmware.md describes it; src/openvelocity/identity.py
 * reads it. The first 13 bytes never change. Later formats may only use the spare bytes.
 */
#define IDENTITY_REPORT 0x50u

/*
 * The stock wheel's number, so that games use what they know about it (docs/decisions/0018-the-stock-usb-number.md).
 * For the owner's own wheel: a public release needs its own decision. Computers tell ours apart by its
 * release number below 1.00 and its longer feature report, before they ask it anything.
 */
#define USB_VENDOR 0x10F5u
#define USB_PRODUCT 0x7077u
#define TEST_BUILD 1u

/* Each at most 9 for the last two: they are single digits in the USB release number. */
#define VERSION_MAJOR 0u
#define VERSION_MINOR 1u
#define VERSION_PATCH 4u
_Static_assert(VERSION_MAJOR <= 9u && VERSION_MINOR <= 9u && VERSION_PATCH <= 9u, "one digit each");

struct identity {
    u8 name[12];       /* "OpenVelocity" */
    u8 format;         /* of this report: 1 */
    u8 board;          /* 1: main chip of the VelocityOne Race */
    u8 major, minor, patch;
    u8 test_build;     /* 1: not for others: a USB number that isn't ours */
    u8 settings;       /* format of report 0x4F */
    u8 stock_minor, stock_major; /* the stock version it was compared with, as 0x0192 */
    u8 spare;
    u8 force[10];      /* what a game last asked for: force_told() in force.c. 0 in front: an older build */
};
_Static_assert(sizeof(struct identity) == 32, "the layout is shared with the computer");

#endif
