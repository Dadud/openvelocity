#ifndef OV_FORCE_H
#define OV_FORCE_H

#include "stm32f1.h"

/* The motor chip plays slots 1 to 13. Slot 0 means "none left". */
#define EFFECTS 13u
#define EFFECT_TYPES 11u
#define FORCE_FRAME 24u

/* The motor chip is ready (1) or gone (0). Any change forgets every effect. */
void force_link(u32 up);
/* Stop and forget every effect. */
void force_reset(void);
/* 1 while there is room for whatever one report may need. */
int force_room(void);
int force_waiting(void);
/* A report from the game, starting with its number. Anything malformed is dropped. */
void force_report(const u8 *report, u32 length);
/* The game wants a new effect. The answer to its next question is force_loaded(). */
void force_create(u32 type);
const u8 *force_loaded(void); /* 5 bytes */
/* FORCE_TOLD bytes about what the game last asked for. Looking also clears the strongest level and the count. */
#define FORCE_TOLD 10u
void force_told(u8 *out);
/* 1: constant forces reach the motor in proportion, without stock's bend. Never more than stock would give. */
void force_even(u32 on);
/* How hard the game pushes the wheel now, before the player's strength setting: 10000 is all it can ask for. */
u32 force_level(void);
/* The next frame for the motor chip, FORCE_FRAME bytes, or 0. Call when the line is free. */
int force_frame(u8 *out, u32 now);
/* The motor chip confirmed a frame. */
void force_confirmed(void);

#endif
