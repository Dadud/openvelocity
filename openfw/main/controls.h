#ifndef OV_CONTROLS_H
#define OV_CONTROLS_H

#include "stm32f1.h"

/*
 * Numbers for the wheel's controls, used by the settings. 0 means nothing.
 * 1 to 16 are the bits of the rim's first two button bytes.
 */
#define A_BUTTON 1u
#define B_BUTTON 2u
#define SELECT_BUTTON 8u
#define PAD_UP 17u
#define PAD_RIGHT 18u
#define PAD_DOWN 19u
#define PAD_LEFT 20u
#define E2_LEFT 21u            /* the rim's dials: a click, never held */
#define E2_RIGHT 22u
#define E1_LEFT 23u
#define E1_RIGHT 24u
#define FIRST_TOGGLE 25u       /* T1 to T5 on the control panel */
#define FIRST_PANEL 30u        /* B1 to B4 */
#define FIRST_OWN 34u          /* View, Menu, Share, GUIDE on the base */
#define CONTROLS 37u

/* What a bind does. 1 to GAME_BUTTONS are the buttons of the control report. */
#define GAME_BUTTONS 124u
#define FIRST_MEDIA 129u       /* volume up, down, mute, play, next, previous */
#define LAST_MEDIA 134u
/* 192 to 239 are kept for macros. */
#define USUAL_JOB 255u         /* what the control does without a bind */

/* One bit per control, bit n for control n. */
struct keys { u32 w[2]; };

static inline u32 has(const struct keys *k, u32 n) { return k->w[n >> 5] >> (n & 31u) & 1u; }
static inline void add(struct keys *k, u32 n) { k->w[n >> 5] |= 1u << (n & 31u); }
static inline void drop(struct keys *k, u32 n) { k->w[n >> 5] &= ~(1u << (n & 31u)); }

static inline int is_dial(u32 n) { return n >= E2_LEFT && n <= E1_RIGHT; }
static inline int is_toggle(u32 n) { return n >= FIRST_TOGGLE && n < FIRST_PANEL; }
static inline int is_button(u32 n) { return n && n <= CONTROLS && !is_dial(n) && !is_toggle(n); }

/* A new rim message: how the two dials moved lately. The same movement comes in several messages. */
void controls_dials(s32 e1, s32 e2);
/* Call every millisecond with everything that is held or switched on. */
void controls_poll(const struct keys *held);
/* The settings were replaced: whatever is held must be let go before it counts again. */
void controls_reset(void);
/* The power button was tapped, for players who gave that a job. */
void controls_power_tap(void);

/* What the game may see: controls doing their usual job. For dials, whether clicks count. */
const struct keys *controls_game(void);
/* Buttons pressed by binds, bit n for button n. */
const u32 *controls_buttons(void);
/* Media keys pressed by binds, bit 0 for FIRST_MEDIA. */
u32 controls_media(void);

#endif
