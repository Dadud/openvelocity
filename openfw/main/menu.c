/*
 * Menus on the wheel's screen. Written from scratch.
 *
 * Screen mode hands a set of controls to the screen until it is left again. Up and down choose
 * a setting, left, right or a dial change it. Changes work at once. Accept keeps a change; back
 * undoes it, or leaves when there is nothing to undo. A game doesn't see these controls.
 */
#include "display.h"
#include "menu.h"
#include "settings.h"
#include "usb.h"

#define REPEAT_AFTER_MS 400u
#define REPEAT_MS 60u

/* Screens the panel already has, in menu order. */
enum { FORCE, SPRING, DAMPER, SMOOTHING, ROTATION, PROFILE, BRIGHTNESS, ITEMS };
static const u8 pages[ITEMS] = {50, 51, 53, 49, 16, 10, 26};

static u8 open, item;          /* open: 0, or 1 + the way it was opened */
static u8 changed;             /* since arriving at this setting or accepting */
static s32 undo;               /* its value before that */
static u32 repeat;
static struct keys before, sticky;

static s32 limited(s32 value, s32 low, s32 high)
{
    return value < low ? low : value > high ? high : value;
}

static s32 value(void)
{
    const struct profile *p = profile();

    switch (item) {
    case FORCE: return p->force;
    case SPRING: return p->spring;
    case DAMPER: return p->damper;
    case SMOOTHING: return p->smoothing;
    case ROTATION: return p->rotation;
    case PROFILE: return settings.active;
    default: return settings.brightness;
    }
}

static void set_value(s32 wanted)
{
    struct profile *p = profile();
    s32 was = value();

    switch (item) {
    case FORCE: p->force = (u8)limited(wanted, 0, 100); break;
    case SPRING: p->spring = (u8)limited(wanted, 0, 100); break;
    case DAMPER: p->damper = (u8)limited(wanted, 0, 100); break;
    case SMOOTHING: p->smoothing = (u8)limited(wanted, 0, 100); break;
    case ROTATION: p->rotation = (u16)limited(wanted, 90, 2600); break;
    case PROFILE: settings.active = (u8)limited(wanted, 0, PROFILES - 1); break;
    default: settings.brightness = (u8)limited(wanted, 10, 100);
    }
    if (value() != was)
        settings_changed();
}

static void change(s32 steps)
{
    s32 was = value();

    set_value(was + steps * (item == ROTATION || item == BRIGHTNESS ? 10 : 1));
    if (!changed && value() != was) {
        changed = 1;
        undo = was;
    }
}

static void show(void)
{
    const struct profile *p = profile();
    u32 force = p->force, digit = (u32)('1' + settings.active);
    static const u16 names[2][4] = {
        {'N' << 8 | 'O', ' ' << 8 | 'U', 'S' << 8 | 'B', 0xFFFF}, /* the crystal is dead: say so */
        {'O' << 8 | 'P', 'E' << 8 | 'N', 0xFFFF, 0xFFFF},
    };
    const u16 *name = names[usb_started()];
    u32 i;
    u8 text[4] = {0xFF, 0xFF, 0xFF, 0xFF};
    u8 *t = text;

    if (force >= 100u)
        *t++ = (u8)('0' + force / 100u);
    if (force >= 10u)
        *t++ = (u8)('0' + force / 10u % 10u);
    *t++ = (u8)('0' + force % 10u);
    *t = '%';
    display_set(STRENGTH_TEXT, (u32)text[0] << 8 | text[1]);
    display_set(STRENGTH_TEXT2, (u32)text[2] << 8 | text[3]);
    for (i = 0; i < 4; i++) {
        display_set(MODE_TEXT + i, 0xFFFF);
        display_set(VERSION_TEXT + i, name[i]);
    }
    display_set(LAST_CONTROL, 0);
    display_set(PROFILE_TEXT, digit << 8 | 0xFFu);
    display_set(PROFILE_NAME, digit << 8 | 0xFFu);
    display_set(PROFILE_ICON, 208u + settings.active);
    display_set(DASH_ROTATION_HIGH, 0);  /* the dash reads both words as one number (EV-247) */
    display_set(DASH_ROTATION, p->rotation);
    display_set(ROTATION_VALUE, p->rotation);
    display_set(FORCE_VALUE, p->force);
    display_set(SPRING_VALUE, p->spring);
    display_set(DAMPER_VALUE, p->damper);
    display_set(SMOOTHING_VALUE, p->smoothing);
    display_set(BRIGHTNESS_VALUE, settings.brightness / 10u);
    display_brightness(settings.brightness);
    display_page(open ? pages[item] : DASH_PAGE);
}

void menu_forget(void) { changed = 0; }

void menu_enter(u32 way)
{
    if (!open)
        open = (u8)(way + 1u);
    changed = 0;
}

void menu_leave(u32 way)
{
    if (open == way + 1u)
        open = 0;
}

void menu_switch(u32 way)
{
    if (open)
        open = 0;
    else
        menu_enter(way);
}

void menu_takes(struct keys *k)
{
    u32 i;

    *k = sticky;
    if (open)
        for (i = 0; i < ROLES; i++)
            if (settings.ways[open - 1u].jobs[i])
                add(k, settings.ways[open - 1u].jobs[i]);
}

void menu_poll(const struct keys *held, const s32 *turns)
{
    struct keys taken;
    const u8 *jobs;
    u32 i;
    s32 turned[ROLES], steps, move;

    /* What the screen took stays hidden until it is let go, so a game never sees half a press. */
    menu_takes(&taken);
    sticky.w[0] = taken.w[0] & held->w[0];
    sticky.w[1] = taken.w[1] & held->w[1];

    if (!display_ready() || (open && !settings.ways[open - 1u].opener))
        open = 0; /* nothing to look at, or no way to close it */
    if (open) {
        jobs = settings.ways[open - 1u].jobs;
        for (i = 0; i < ROLES; i++)
            turned[i] = (s32)(dial_clicks(turns, jobs[i]) + (jobs[i] && has(held, jobs[i]) && !has(&before, jobs[i])));
        steps = turned[MORE] + turned[DIAL_MORE] - turned[LESS] - turned[DIAL_LESS];
        move = turned[NEXT] - turned[PREVIOUS];

        /* Holding left or right keeps going. */
        if ((jobs[MORE] && has(held, jobs[MORE])) != (jobs[LESS] && has(held, jobs[LESS]))) {
            if (++repeat >= REPEAT_AFTER_MS) {
                repeat -= REPEAT_MS;
                steps += jobs[MORE] && has(held, jobs[MORE]) ? 1 : -1;
            }
        } else
            repeat = 0;
        if (turned[BACK]) {
            if (changed)
                set_value(undo);
            else
                open = 0;
            changed = 0;
        } else if (turned[ACCEPT])
            changed = 0;
        else if (move) {
            item = (u8)((item + (u32)(move % (s32)ITEMS + (s32)ITEMS)) % ITEMS);
            changed = 0;
        } else if (steps)
            change(steps);
    }
    if (!open)
        repeat = 0;
    before = *held;
    show();
}
