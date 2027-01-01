/* A small USB controller of our own, for the rim and the pedals. Both chips have the USB part of an STM32F103. */
#ifndef OV_PLUG_H
#define OV_PLUG_H

#include "chip.h"

#define COMMAND 0x64u  /* stock's report number for commands and answers */
#define IDENTITY 0x50u /* docs/decisions/0009-recognising-our-firmware.md */
#define CONTROLS 1u
#define IDENTITY_SIZE 33u

/* What each program brings. */
extern const u8 plug_device[18];
extern const u8 plug_identity[IDENTITY_SIZE];
extern const u8 plug_report[];
extern const u32 plug_report_size;
extern const char plug_name[];
void plug_command(const u8 *m, u32 length); /* a command from the computer */
void plug_visible(int yes);                 /* the resistor that tells a computer we are there */

/* Once the USB part has its clock and the pins are its own. */
void plug_start(void);
void plug_poll(void);
/* The controls as they are now, report number first. Sent when something changed. */
void plug_controls(const u8 *report, u32 length);
/* Has a computer set us up? Only then can it ask for an update. */
int plug_ready(void);
/* One answer, sent as soon as there is room. */
void plug_answer(const u8 *report, u32 length);

#endif
