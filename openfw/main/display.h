#ifndef OV_DISPLAY_H
#define OV_DISPLAY_H

#include "stm32f1.h"

/* Values on the display's own screens, in the order display.c lists their addresses. */
enum {
    PROFILE_TEXT, STRENGTH_TEXT, STRENGTH_TEXT2, MODE_TEXT, MODE_TEXT2, MODE_TEXT3, MODE_TEXT4,
    DASH_ROTATION_HIGH, DASH_ROTATION, VERSION_TEXT, VERSION_TEXT2, VERSION_TEXT3, VERSION_TEXT4, LAST_CONTROL,
    ROTATION_VALUE, SMOOTHING_VALUE, FORCE_VALUE, SPRING_VALUE, DAMPER_VALUE, BRIGHTNESS_VALUE,
    PROFILE_NAME, PROFILE_ICON,
    /* these follow the controls all the time */
    STEERING_DOT, CLUTCH_BAR, BRAKE_BAR, THROTTLE_BAR, FOURTH_BAR,
    CELLS, FIRST_LIVE = STEERING_DOT,
};

#define DASH_PAGE 7u

void display_start(int crystal);
/* Call every millisecond. */
void display_poll(void);
/* 1 while the display answers. */
int display_ready(void);
/* These only note what should be on the screen. Differences go out one message at a time. */
void display_set(u32 cell, u32 value);
void display_page(u32 page);
void display_brightness(u32 percent);
/* The first `count` of the ten lights along the top of the dash. */
void display_lights(u32 count);

#endif
