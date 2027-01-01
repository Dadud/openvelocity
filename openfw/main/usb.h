#ifndef OV_USB_H
#define OV_USB_H

#include "stm32f1.h"

#define CONTROL_REPORT 1u      /* controls, to the computer */
#define CONTROL_SIZE 57u       /* with its report number */
#define MEDIA_REPORT 0x4Eu   /* media keys, to the computer: 1 byte */
#define COMMAND_REPORT 0x67u   /* commands, from the computer */

/* Needs the 72 MHz clock and PA11/PA12 left alone by everyone else. */
void usb_start(void);
void usb_stop(void);
/* 1 from usb_start to usb_stop. Without the crystal, USB is never started. */
int usb_started(void);
/* Call on every pass of the main loop. */
void usb_poll(void);
/* 1 while a computer has set us up and the bus is awake. */
int usb_ready(void);
/* Milliseconds after which the computer wants an unchanged report again; 0 for never. */
u32 usb_idle(void);
/* Queue a report. Returns 0 if the last one hasn't been collected yet. */
int usb_send(const u8 *report, u32 length);
/* Supplied by the main program. */
void wait_ms(u32 ms);
/* Supplied by the main program: a complete report arrived. */
void usb_received(const u8 *report, u32 length);
/* Supplied by the main program: 0 makes the computer wait before sending another report. */
int usb_room(void);
/* Supplied by the main program: the computer asks for a new force effect. */
void usb_create_effect(u32 type);
/* Supplied by the main program: the 5-byte answer about the last new effect. */
const u8 *usb_effect_created(void);
/* Supplied by the main program: the settings report, SETTINGS_REPORT first. */
const u8 *usb_settings(void);
/* Supplied by the main program: new settings from the computer. 0 refuses them. */
int usb_new_settings(const u8 *report);
/* Supplied by the main program: the current control report, for a computer that asks. */
const u8 *usb_current(void);
/* Supplied by the main program: the same for the media keys. */
const u8 *usb_media(void);

#endif
