#ifndef OV_MENU_H
#define OV_MENU_H

#include "stm32f1.h"

/*
 * Numbers for the rim's controls, used by the settings. 1 to 8 and 9 to 16 are the bits of
 * the rim's first two button bytes. 0 means nothing.
 */
#define BACK_BUTTON 7u
#define SELECT_BUTTON 8u
#define PAD_UP 17u
#define PAD_RIGHT 18u
#define PAD_DOWN 19u
#define PAD_LEFT 20u
#define E2_LEFT 21u
#define E2_RIGHT 22u
#define E1_LEFT 23u
#define E1_RIGHT 24u
#define CONTROLS 24u

/* A new rim message: clicks of the two dials since the last one. */
void menu_dials(s32 e1, s32 e2);
/* Call every millisecond with the held controls, bit n for control n. */
void menu_poll(u32 held);
/* The controls a game must not see now, bit n for control n. */
u32 menu_hides(void);

#endif
