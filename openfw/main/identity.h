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
 * 1209:0001 is the pid.codes number reserved for private testing. It must never ship:
 * a released firmware needs its own number.
 */
#define USB_VENDOR 0x1209u
#define USB_PRODUCT 0x0001u
#define TEST_BUILD (USB_VENDOR == 0x1209u && USB_PRODUCT < 0x0010u)

/* Each at most 9 for the last two: they are single digits in the USB release number. */
#define VERSION_MAJOR 0u
#define VERSION_MINOR 1u
#define VERSION_PATCH 2u
_Static_assert(VERSION_MAJOR <= 9u && VERSION_MINOR <= 9u && VERSION_PATCH <= 9u, "one digit each");

struct identity {
    u8 name[12];       /* "OpenVelocity" */
    u8 format;         /* of this report: 1 */
    u8 board;          /* 1: main chip of the VelocityOne Race */
    u8 major, minor, patch;
    u8 test_build;     /* 1: carries the testing-only USB number */
    u8 settings;       /* format of report 0x4F */
    u8 stock_minor, stock_major; /* the stock version it was compared with, as 0x0192 */
    u8 spare[11];
};
_Static_assert(sizeof(struct identity) == 32, "the layout is shared with the computer");

#endif
