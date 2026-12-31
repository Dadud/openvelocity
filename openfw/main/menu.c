/*
 * Menus on the wheel's screen. Written from scratch.
 *
 * SELECT hands the D-pad and the second dial to the screen, and takes them back. Up and down
 * choose a setting, the dial or left and right change it. Changes work at once. While the
 * menu is open a game doesn't see these controls. Which controls do this is a setting.
 */
#include "display.h"
#include "menu.h"
#include "settings.h"

#define REPEAT_AFTER_MS 400u
#define REPEAT_MS 60u

/* Screens the panel already has, in menu order. */
enum { FORCE, SPRING, DAMPER, SMOOTHING, ROTATION, PROFILE, BRIGHTNESS, ITEMS };
static const u8 pages[ITEMS] = {50, 51, 53, 49, 16, 10, 26};

static u8 open, item;
static u32 before, hidden, repeat;
static s32 clicks[2];          /* E1, E2 */

void menu_dials(s32 e1, s32 e2)
{
    clicks[0] += e1;
    clicks[1] += e2;
}

static s32 limited(s32 value, s32 low, s32 high)
{
    return value < low ? low : value > high ? high : value;
}

static void change(s32 steps)
{
    struct profile *p = profile();
    u32 was = (u32)p->rotation << 16 | (u32)settings.active << 8 | settings.brightness;
    u8 *strength, old;

    switch (item) {
    case ROTATION:
        p->rotation = (u16)limited(p->rotation + 10 * steps, 90, 2600);
        break;
    case PROFILE:
        settings.active = (u8)limited(settings.active + steps, 0, PROFILES - 1);
        break;
    case BRIGHTNESS:
        settings.brightness = (u8)limited(settings.brightness + 10 * steps, 10, 100);
        break;
    default:
        strength = item == FORCE ? &p->force : item == SPRING ? &p->spring :
                   item == DAMPER ? &p->damper : &p->smoothing;
        old = *strength;
        *strength = (u8)limited(old + steps, 0, 100);
        if (*strength != old)
            settings_changed();
    }
    if (was != ((u32)p->rotation << 16 | (u32)settings.active << 8 | settings.brightness))
        settings_changed();
}

/* Clicks of a dial, when the control is one of a dial's two directions. */
static s32 dial(u32 control)
{
    s32 turned;

    if (control < E2_LEFT)
        return 0;
    turned = clicks[control < E1_LEFT];
    if (control == E2_LEFT || control == E1_LEFT)
        turned = -turned;
    return turned > 0 ? turned : 0;
}

static void show(void)
{
    const struct profile *p = profile();
    u32 force = p->force, digit = (u32)('1' + settings.active);
    static const u16 name[4] = {'O' << 8 | 'P', 'E' << 8 | 'N', 0xFFFF, 0xFFFF};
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

u32 menu_hides(void) { return hidden; }

void menu_poll(u32 held)
{
    u32 pressed, i, screen = 0;
    s32 turned[ROLES];

    /* A control used as a button may also be a dial: a click then counts as a press. */
    held &= ~1u;
    pressed = held & ~before;
    before = held;
    for (i = 0; i < ROLES; i++) {
        u32 control = settings.controls[i];

        turned[i] = dial(control) + (control && pressed >> control & 1u);
        if (control && (i == OPEN || open))
            screen |= 1u << control;
    }
    clicks[0] = clicks[1] = 0;

    if (!display_ready()) {
        open = 0; /* no screen, no menu: every control belongs to the game */
        hidden &= held;
        show();
        return;
    }
    if (turned[OPEN] || (open && (turned[BACK] || !settings.controls[OPEN])))
        open = !open;
    else if (open) {
        s32 steps = turned[MORE] + turned[DIAL_MORE] - turned[LESS] - turned[DIAL_LESS];
        s32 move = turned[NEXT] - turned[PREVIOUS];
        u32 more = settings.controls[MORE], less = settings.controls[LESS];

        /* Holding left or right keeps going. */
        if ((more && held >> more & 1u) != (less && held >> less & 1u)) {
            if (++repeat >= REPEAT_AFTER_MS) {
                repeat -= REPEAT_MS;
                steps += more && held >> more & 1u ? 1 : -1;
            }
        } else
            repeat = 0;
        if (move)
            item = (u8)((item + (u32)(move % (s32)ITEMS + (s32)ITEMS)) % ITEMS);
        else if (steps)
            change(steps);
    }
    if (!open)
        repeat = 0;

    /* What the screen took stays hidden until it is let go, so a game never sees half a press. */
    hidden = ((hidden | screen) & held) | (screen & ~((1u << E2_LEFT) - 1u));
    show();
}
