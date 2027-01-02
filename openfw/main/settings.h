#ifndef OV_SETTINGS_H
#define OV_SETTINGS_H

#include "stm32f1.h"

/*
 * One layout everywhere: in flash, in USB feature report 0x4F, and in src/openvelocity/
 * settings.py. docs/decisions/0007-one-settings-format.md describes it.
 */
#define SETTINGS_REPORT 0x4Fu
#define SETTINGS_VERSION 2u
#define PROFILES 4u
#define BINDS 16u

struct profile {
    u16 rotation;      /* degrees from lock to lock, 90 to 2600 */
    u8 force, spring, damper, smoothing; /* 0 to 100 */
    u8 even;           /* 1: a game's constant force without stock's bend at half force (EV-392) */
    u8 zero;
};

/* The ways to open the wheel's screen, and what a control does there. */
enum { BY_LONG, BY_DOUBLE, BY_TOGGLE, WAYS };
enum { PREVIOUS, NEXT, LESS, MORE, DIAL_LESS, DIAL_MORE, ACCEPT, BACK, ROLES };

/* Controls are numbers from controls.h. */
struct way {
    u8 opener;         /* 0: this way isn't used */
    u8 jobs[ROLES];
};

/* One control's own jobs: button numbers, media keys or USUAL_JOB from controls.h. */
struct bind {
    u8 control, quick, slow; /* slow 0: quick acts at once and lasts until release */
};

struct settings {
    u8 version, active, brightness; /* brightness 10 to 100 */
    u8 power_tap;      /* what a tap on the power button does; 0, as in stock, is nothing */
    struct way ways[WAYS];
    u8 zero;
    struct profile profiles[PROFILES];
    struct bind binds[BINDS];
};
_Static_assert(sizeof(struct settings) == 112, "the layout is shared with the computer");

extern struct settings settings;

/* Before the motor gets power: it may erase a flash page, which stops everything for 40 ms. */
void settings_load(void);
/* 1 and in use if every value is allowed; otherwise 0 and nothing changes. */
int settings_replace(const u8 *bytes);
/* Something in `settings` changed: save it once it has been left alone for a while. */
void settings_changed(void);
/* Call every millisecond. */
void settings_poll(void);
/* Finish any save now. */
void settings_flush(void);

static inline struct profile *profile(void) { return &settings.profiles[settings.active]; }

#endif
