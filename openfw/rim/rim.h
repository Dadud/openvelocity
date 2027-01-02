#ifndef OV_RIM_H
#define OV_RIM_H

#include "ch32v208.h"

void *memset(void *to, int value, __SIZE_TYPE__ length);
void *memcpy(void *to, const void *from, __SIZE_TYPE__ length);
void wait_ms(u32 ms);

/* The link to the base. */
void link_start(u32 rim);
void link_send(const u8 *message, u32 length);
u32 link_answer(u8 *packet);  /* a new answer from the base: its length, else 0 */
u32 link_silence(void);       /* messages in a row without an answer */
void link_interrupt(void) INTERRUPT;

/* The rim's own USB plug. */
void usb_start(void);
void usb_controls(const u8 *message);
int usb_wants_update(void);
int usb_reached(void); /* has a computer set us up? */

#endif
