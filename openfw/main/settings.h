#ifndef OV_SETTINGS_H
#define OV_SETTINGS_H

#include "stm32f1.h"

/*
 * One layout everywhere: in flash, in USB feature report 0x4F, and in src/openvelocity/
 * settings.py. docs/decisions/0007-one-settings-format.md describes it.
 */
#define SETTINGS_REPORT 0x4Fu
#define SETTINGS_VERSION 1u
#define PROFILES 4u

struct profile {
    u16 rotation;      /* degrees from lock to lock, 90 to 2600 */
    u8 force, spring, damper, smoothing; /* 0 to 100 */
    u8 zero[2];
};

/* What a control does for the wheel's screen. Each entry is a control number from menu.h. */
enum { OPEN, PREVIOUS, NEXT, LESS, MORE, DIAL_LESS, DIAL_MORE, BACK, ROLES };

struct settings {
    u8 version, active, brightness, zero; /* brightness 10 to 100 */
    u8 controls[ROLES];
    struct profile profiles[PROFILES];
};
_Static_assert(sizeof(struct settings) == 44, "the layout is shared with the computer");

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
