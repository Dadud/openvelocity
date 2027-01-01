/*
 * What each control does: its usual job, a bind, or the wheel's screen. Written from scratch.
 *
 * A bind without a second job acts the moment the control is pressed and lasts until it is let
 * go, as push-to-talk needs. With a job for a long press too, the wheel first waits to see
 * which one is meant. The controls that open the screen work the same way.
 */
#include "controls.h"
#include "display.h"
#include "menu.h"
#include "settings.h"

#define LONG_MS 500u
#define DOUBLE_MS 300u         /* longest first press, and longest pause before the second */
#define TAP_MS 50u             /* how long a finished short press is shown */
#define CLICK_MS 30u           /* a dial click, then a gap so each one counts */
#define CLICK_GAP_MS 20u
#define CLICKS_WAITING 20u
#define SCREEN 254u            /* only used in here: open or close the screen */

enum { IDLE, WAITING, SECOND, HELD };
struct press {
    u16 ms;
    u8 phase, now;             /* the job being done while held */
    u8 tap, tap_left;          /* a finished short press still being shown */
    u8 clicks;
};
static struct press binds[BINDS], openers[2], power;
static struct keys game;
static u32 buttons[4], media;
static s32 clicks[2];          /* E1, E2 */
static u8 dial_rest[2];        /* ms in which a dial that just clicked is not heard */
static u8 toggle_used;

const struct keys *controls_game(void) { return &game; }
const u32 *controls_buttons(void) { return buttons; }
u32 controls_media(void) { return media; }

/* The rim repeats each movement for some 40 ms, and one click can fall into two such rounds (EV-245).
   Stock hears a dial once in 100 ms too. */
#define DIAL_REST_MS 100u

void controls_dials(s32 e1, s32 e2)
{
    s32 moved[2];
    u32 i;

    moved[0] = e1;
    moved[1] = e2;
    for (i = 0; i < 2u; i++)
        if (moved[i] && !dial_rest[i]) {
            clicks[i] += moved[i] > 0 ? 1 : -1;
            dial_rest[i] = DIAL_REST_MS;
        }
}

static void act(u32 job, u32 control)
{
    if (job == USUAL_JOB)
        add(&game, control);
    else if (job >= FIRST_MEDIA && job <= LAST_MEDIA)
        media |= 1u << (job - FIRST_MEDIA);
    else if (job && job <= GAME_BUTTONS)
        buttons[job >> 5] |= 1u << (job & 31u);
}

static void tap(struct press *p, u32 job)
{
    p->tap = (u8)job;
    p->tap_left = TAP_MS;
}

/* Forget the press in progress; the control must be let go first. */
static void cancel(struct press *p)
{
    p->phase = HELD;
    p->now = 0;
    p->clicks = 0;
}

/* Returns 1 when the screen should open or close. */
static int press_poll(struct press *p, u32 control, u32 down, u32 quick, u32 slow, int twice)
{
    int screen = 0;

    p->ms++;
    switch (p->phase) {
    case IDLE:
        if (!down)
            break;
        p->ms = 0;
        p->phase = slow || twice ? WAITING : HELD;
        p->now = slow || twice ? 0 : (u8)quick;
        break;
    case WAITING:
        if (!down) {
            p->ms = 0;
            p->phase = twice ? SECOND : IDLE;
            if (!twice)
                tap(p, quick);
        } else if (p->ms >= (twice ? DOUBLE_MS : LONG_MS)) {
            p->phase = HELD;
            screen = slow == SCREEN;
            p->now = twice ? (u8)quick : screen ? 0 : (u8)slow;
        }
        break;
    case SECOND:
        if (down) {
            p->phase = HELD;
            p->now = 0;
            screen = 1;
        } else if (p->ms >= DOUBLE_MS) {
            p->phase = IDLE;
            tap(p, quick);
        }
        break;
    default:
        if (!down) {
            p->phase = IDLE;
            p->now = 0;
        }
    }
    if (p->tap_left) {
        p->tap_left--;
        act(p->tap, control);
    }
    act(p->now, control);
    return screen;
}

/* Clicks come faster than a computer can count key presses, so they queue up. */
static void dial_poll(struct press *p, u32 control, u32 turned, u32 job)
{
    turned += p->clicks;
    p->clicks = (u8)(turned > CLICKS_WAITING ? CLICKS_WAITING : turned);
    if (p->ms)
        p->ms--;
    else if (p->clicks) {
        p->clicks--;
        p->ms = CLICK_MS + CLICK_GAP_MS - 1u;
    }
    if (p->ms >= CLICK_GAP_MS)
        act(job, control);
}

u32 dial_clicks(const s32 *turns, u32 control)
{
    s32 turned;

    if (!is_dial(control))
        return 0;
    turned = turns[control < E1_LEFT];
    if (control == E2_LEFT || control == E1_LEFT)
        turned = -turned;
    return turned > 0 ? (u32)turned : 0;
}

void controls_reset(void)
{
    u32 i;

    for (i = 0; i < BINDS; i++) {
        cancel(&binds[i]);
        binds[i].ms = 0;
        binds[i].tap_left = 0;
    }
    for (i = 0; i < 2; i++) {
        cancel(&openers[i]);
        openers[i].tap_left = 0;
    }
    menu_forget();
}

void controls_power_tap(void) { tap(&power, settings.power_tap); }

void controls_poll(const struct keys *held)
{
    struct keys taken, openers_now = {{0, 0}};
    u32 i, toggle = settings.ways[BY_TOGGLE].opener;
    int screen = display_ready();

    menu_takes(&taken);
    game = *held;
    for (i = E2_LEFT; i <= E1_RIGHT; i++)
        add(&game, i);
    buttons[0] = buttons[1] = buttons[2] = buttons[3] = media = 0;
    press_poll(&power, 0, 0, 0, 0, 0);

    /* Without a screen, the controls that open it are like any other. */
    for (i = 0; i < 2; i++) {
        u32 control = settings.ways[i].opener, quick = USUAL_JOB, n;

        if (!control || !screen || has(&taken, control)) {
            cancel(&openers[i]);
            openers[i].tap_left = 0;
            continue;
        }
        for (n = 0; n < BINDS; n++)
            if (settings.binds[n].control == control)
                quick = settings.binds[n].quick;
        add(&openers_now, control);
        drop(&game, control);
        if (press_poll(&openers[i], control, has(held, control), quick, i == BY_LONG ? SCREEN : 0, i == BY_DOUBLE))
            menu_switch(i);
    }
    if (toggle && screen) {
        drop(&game, toggle);
        if (!has(held, toggle)) {
            toggle_used = 0;
            menu_leave(BY_TOGGLE);
        } else if (!toggle_used) {
            toggle_used = 1;
            menu_enter(BY_TOGGLE);
        }
    } else
        toggle_used = 0;

    for (i = 0; i < BINDS; i++) {
        const struct bind *b = &settings.binds[i];

        if (!b->control)
            continue;
        if (has(&openers_now, b->control) || has(&taken, b->control)) {
            cancel(&binds[i]);
            if (is_dial(b->control))
                binds[i].ms = 0;
            continue;
        }
        drop(&game, b->control);
        if (is_dial(b->control))
            dial_poll(&binds[i], b->control, dial_clicks(clicks, b->control), b->quick);
        else
            press_poll(&binds[i], b->control, has(held, b->control), b->quick, b->slow, 0);
    }

    menu_poll(held, clicks);
    for (i = 0; i < 2u; i++) {
        clicks[i] = 0;
        if (dial_rest[i])
            dial_rest[i]--;
    }
    menu_takes(&taken); /* it may have opened just now */
    game.w[0] &= ~taken.w[0];
    game.w[1] &= ~taken.w[1];
}
