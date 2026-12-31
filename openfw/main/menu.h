#ifndef OV_MENU_H
#define OV_MENU_H

#include "controls.h"

/* Screen mode: open it one of the ways in settings.h, leave it, or whichever applies. */
void menu_enter(u32 way);
void menu_leave(u32 way);      /* only if it was opened that way */
void menu_switch(u32 way);
/* Call every millisecond with what is held and the clicks of E1 and E2 since the last call. */
void menu_poll(const struct keys *held, const s32 *turns);
/* The controls that belong to the screen now. The game and the binds must not see them. */
void menu_takes(struct keys *k);
/* The settings were replaced, so there is no change left to undo. */
void menu_forget(void);
/* Clicks in one direction, when the control is one of a dial's two directions. */
u32 dial_clicks(const s32 *turns, u32 control);

#endif
