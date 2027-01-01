/*
 * What the force should be: a game's effects, springs and drag, and the end stop. Once a millisecond.
 * It gives the same force as stock's program, which was measured from outside (EV-241, EV-242, EV-371).
 */
#include "motor.h"

enum { SET_EFFECT = 1, ENVELOPE, CONDITION, PERIODIC, CONSTANT, RAMP, OPERATION = 10, FREE, CONTROL };
enum { K_CONSTANT = 1, K_RAMP, K_SQUARE, K_SINE, K_TRIANGLE, K_FALLING, K_RISING, K_SPRING, K_DAMPER, K_INERTIA, K_FRICTION };
#define SLOTS 15u              /* stock has 14, numbered from 1 */
#define NO_END 0x7FFFu
#define PI 3.14159265f
#define PER_COUNT (2.0f * PI / (float)TURN)

#define GAME_FULL 0.891f       /* what a constant force of 10000 comes to */
#define SOFT_MS 2000u          /* a third of the force for this long after the center is found */
#define RELAX (80.0f / FULL)   /* below this for 0.1 s, standing still: no force */
#define WAKE (300.0f / FULL)   /* until above this */
#define STILL 25               /* counts */
#define SLIDER_SPRING 0.509f   /* per rad with the slider at 100 */
#define SPRING_MOST 0.85f
#define DRAG 0.0008f           /* per rad/s: always there */
#define SLIDER_DRAG 0.0156f    /* and with the slider at 100 */
#define GAME_DAMPER 0.0039f    /* per rad/s at 10000 */
#define GAME_FRICTION (-0.0047f) /* as stock: it eases the drag */
#define STOP_SLACK 100         /* counts past the limit before the end stop pushes */
#define STOP_SLOPE 0.0006f     /* of full force for each count after that */
#define GENTLE_MS 2000u        /* and it gives a third for this long after another range was chosen, as stock */
#define STOP_MOVES 8.0f        /* counts a ms the limit moves in when a smaller one is chosen: about 180 degrees a second */
#define SILENT_MS 200u         /* without a word from the main chip: no force. Stock keeps it for ever */
#define RETURN_MS 500.0f       /* and this long to come back */

static struct effect {
    u8 kind, axes, towards, gain, playing, repeats, has_envelope;
    u16 duration;
    u32 since;
    s16 constant, from, to;
    u16 first, last, rise, fall;
    u16 size, phase, period;
    s16 offset;
    s16 middle, right, left;
    u16 dead;
    float held1, held2;        /* of the sine's filter */
} effects[SLOTS];

static u32 ms, enabled = 1, paused, ready_at, have_settings, moved_at, relaxed, gentle_until;
static u32 range = 900, strength, damper, spring;
static s32 rest;
static float limit, back = 1.0f;
static float new1, new2, new3, old1, old2, old3;

static u32 u(const u8 *b) { return b[0] | (u32)b[1] << 8; }
static s16 s(const u8 *b) { return (s16)u(b); }
static float absolute(float x) { return x < 0 ? -x : x; }
static float within(float x, float most) { return x > most ? most : x < -most ? -most : x; }

static float sine(float x) /* x in turns, 0 to 1 */
{
    float y;

    if (x > 0.75f)
        x -= 1.0f;
    else if (x > 0.25f)
        x = 0.5f - x;
    x *= 2.0f * PI;
    y = x * x;
    return x * (1.0f + y * (-1.6666667e-1f + y * (8.3333310e-3f + y * (-1.9840874e-4f + y * 2.7525562e-6f))));
}

void force_forget(void)
{
    u32 i;

    for (i = 0; i < SLOTS; i++)
        effects[i].kind = effects[i].playing = effects[i].has_envelope = 0;
}

static void stop_all(void)
{
    u32 i;

    for (i = 0; i < SLOTS; i++)
        effects[i].playing = 0;
}

static void clear(struct effect *e)
{
    u8 *b = (u8 *)e;
    u32 i;

    for (i = 0; i < sizeof *e; i++)
        b[i] = 0;
}

void force_message(const u8 *m)
{
    u32 slot = m[1];
    struct effect *e = &effects[slot < SLOTS ? slot : 0];

    if (m[0] == CONTROL) {
        if (slot == 3u || slot == 4u)
            stop_all();
        if (slot == 4u)
            force_forget();
        if (slot == 1u || slot == 2u)
            enabled = slot == 1u;
        if (slot == 5u || slot == 6u)
            paused = slot == 5u;
        return;
    }
    if (m[0] == FREE && slot == 0xFFu) {
        for (slot = 0; slot < SLOTS; slot++)
            clear(&effects[slot]);
        return;
    }
    if (!slot || slot >= SLOTS)
        return;
    switch (m[0]) {
    case SET_EFFECT:
        e->kind = m[2];
        e->duration = (u16)u(m + 3);
        e->gain = m[9];
        e->axes = m[11];
        e->towards = m[12];
        break;
    case ENVELOPE:
        e->first = (u16)u(m + 2);
        e->last = (u16)u(m + 4);
        e->rise = (u16)u(m + 6);
        e->fall = (u16)u(m + 8);
        e->has_envelope = 1;
        break;
    case CONDITION:
        if (m[2] & 15u)
            break; /* another axis */
        e->middle = s(m + 3);
        e->right = s(m + 5);
        e->left = s(m + 7);
        e->dead = (u16)u(m + 13);
        break;
    case PERIODIC:
        e->size = (u16)u(m + 2);
        e->offset = s(m + 4);
        e->phase = (u16)u(m + 6);
        e->period = (u16)u(m + 8);
        break;
    case CONSTANT:
        e->constant = s(m + 2);
        break;
    case RAMP:
        e->from = s(m + 2);
        e->to = s(m + 4);
        break;
    case OPERATION:
        if (m[2] == 2u)
            stop_all();
        e->playing = m[2] == 1u || m[2] == 2u;
        e->since = ms;
        e->held1 = e->held2 = 0;
        e->repeats = m[3];
        break;
    case FREE:
        clear(e);
        break;
    }
}

/* 45 01: the range, and the strengths in percent. Bytes 2 and 3, the main chip's idea of the end stop, do nothing in stock
 * either (EV-371): this chip has its own. */
void force_settings(const u8 *m)
{
    u32 wide = u(m + 4);

    wide = wide < 40u ? 40u : wide > 2520u ? 2520u : wide;
    strength = m[7] > 100u ? 100u : m[7];
    damper = m[9] > 100u ? 100u : m[9];
    spring = m[10] > 100u ? 100u : m[10];
    if (range != wide)
        gentle_until = ms + GENTLE_MS;
    range = wide;
    if (!have_settings)
        limit = (float)range * ((float)TURN / 720.0f);
    have_settings = 1;
}

void force_ready(void) { ready_at = ms; }

static int plays(const struct effect *e)
{
    u32 times = e->repeats ? e->repeats : 1u;

    return e->playing && e->kind && (e->duration == NO_END || e->repeats == 0xFFu || ms - e->since < e->duration * times);
}

/* Effects that depend on time alone. 1 is a full constant force. */
static float play(struct effect *e)
{
    float t = (float)(ms - e->since), at, level, whole;

    if (e->axes != 4u && !(e->axes & 1u))
        return 0;
    if (e->kind == K_CONSTANT)
        level = (float)e->constant;
    else if (e->kind == K_RAMP) {
        at = e->duration ? t / (float)e->duration : 1.0f;
        level = (float)e->from + (float)(e->to - e->from) * (at < 1.0f ? at : 1.0f);
    } else {
        u32 period = e->period ? e->period : 1u;

        at = (float)((ms - e->since) % period) / (float)period + (float)(e->phase % 36000u) / 36000.0f;
        at -= at >= 1.0f ? 1.0f : 0.0f;
        level = e->kind == K_SQUARE ? (at < 0.5f ? 1.0f : -1.0f) : e->kind == K_SINE ? sine(at) :
                e->kind == K_TRIANGLE ? 1.0f - 4.0f * absolute(at - 0.5f) : e->kind == K_FALLING ? 1.0f - 2.0f * at : 2.0f * at - 1.0f;
        level = 2.0f * (float)e->offset + (float)e->size * level;
        if (e->kind == K_SQUARE)
            level *= 2.0f;
    }
    if (e->has_envelope) {
        whole = absolute(level);
        if (e->rise && t < (float)e->rise)
            whole = (float)e->first + (whole - (float)e->first) * t / (float)e->rise;
        else if (e->fall && e->duration != NO_END && t > (float)e->duration - (float)e->fall)
            whole += ((float)e->last - whole) * (t - (float)e->duration + (float)e->fall) / (float)e->fall;
        level = level < 0 ? -whole : whole;
    }
    level *= (float)e->gain / (255.0f * 10000.0f);
    if (e->kind == K_CONSTANT) {
        whole = absolute(level);
        whole = whole <= 0.5f ? 1.5f * whole : 0.75f + 0.5f * (whole - 0.5f);
        level = level < 0 ? -whole : whole;
    }
    if (e->kind == K_SINE) { /* stock keeps fast shaking down, for sine waves alone: to a ninth, half way at 23.5 Hz */
        whole = level + 1.8780478f * e->held1 - 0.88494304f * e->held2;
        level = 0.12654749f * whole - 0.20765964f * e->held1 + 0.08800738f * e->held2;
        e->held2 = e->held1;
        e->held1 = whole;
    }
    at = (float)e->towards / 255.0f;
    return level * sine(at >= 1.0f ? 0.0f : at);
}

/* Springs and drag. Each slider works alone and also scales the game's effects of its kind. */
static float resist(float angle, float speed)
{
    float half = (float)range * (PI / 360.0f), drag, pull = 0, value, slider = (float)damper / 100.0f;
    u32 i, own = 1;

    drag = DRAG + SLIDER_DRAG * slider;
    for (i = 1; enabled && !paused && i < SLOTS; i++) {
        const struct effect *e = &effects[i];

        if (e->kind < K_SPRING || !plays(e))
            continue;
        if (e->kind == K_SPRING) {
            value = angle / half * 10000.0f - (float)e->middle;
            value = absolute(value) <= (float)e->dead ? 0 : value > 0 ? value - (float)e->dead : value + (float)e->dead;
            pull -= value * (float)(value > 0 ? e->right : e->left) * 1e-8f * (float)e->gain / 255.0f * GAME_FULL;
            own = 0;
        } else if (e->kind != K_INERTIA)
            drag += (e->kind == K_DAMPER ? GAME_DAMPER : GAME_FRICTION) * (float)(speed > 0 ? e->right : e->left) * 1e-4f *
                    (float)e->gain / 255.0f * slider;
    }
    if (own)
        pull = -within(SLIDER_SPRING * angle, SPRING_MOST);
    return pull * (float)spring / 100.0f - drag * speed;
}

/* Outside the range it pushes back. A newly chosen smaller range closes in slowly. */
static float end_stop(s32 position)
{
    float goal = (float)range * ((float)TURN / 720.0f), past;

    limit = limit > goal + STOP_MOVES ? limit - STOP_MOVES : goal;
    past = absolute((float)position) - limit - (float)STOP_SLACK;
    if (past <= 0)
        return 0;
    past = past * STOP_SLOPE < 3.0f ? past * STOP_SLOPE : 3.0f;
    if ((s32)(gentle_until - ms) > 0)
        past /= 3.0f;
    return position > 0 ? -past : past;
}

/* `heard`: ms since the main chip's last message. `heat`: the temperature reading, lower is hotter. */
float force_step(s32 position, float speed, u32 heard, u32 heat)
{
    float raw = 0, now, all, angle = (float)position * PER_COUNT;
    u32 i;

    ms++;
    if (!have_settings || heard > SILENT_MS) {
        new1 = new2 = new3 = old1 = old2 = old3 = 0;
        back = 0;
        return 0;
    }
    back = back + 1.0f / RETURN_MS < 1.0f ? back + 1.0f / RETURN_MS : 1.0f;
    for (i = 1; enabled && !paused && i < SLOTS; i++)
        if (effects[i].kind && effects[i].kind < K_SPRING && plays(&effects[i]))
            raw += play(&effects[i]);
    /* Goes most of the way at once, a tenth too far after 4 ms, and is back within 1% after 20 ms. */
    now = 0.93855f * raw - 1.763f * new1 + 1.14042f * new2 - 0.28037f * new3 + 1.96671f * old1 - 1.3313f * old2 + 0.32899f * old3;
    new3 = new2;
    new2 = new1;
    new1 = raw;
    old3 = old2;
    old2 = old1;
    old1 = now;
    all = (now * GAME_FULL + resist(angle, speed)) * (float)strength / 100.0f;
    all = within(all + end_stop(position), 1.0f);
    if (ms - ready_at < SOFT_MS)
        all /= 3.0f;
    if (absolute(all) > (relaxed ? WAKE : RELAX) || position - rest > STILL || rest - position > STILL) {
        relaxed = 0;
        moved_at = ms;
        rest = position;
    } else if (ms - moved_at >= 100u)
        relaxed = 1;
    if (relaxed)
        return 0;
    /* Hot: down to a tenth, by stock's own line. */
    all *= heat < 232u ? 0.1f : heat < 573u ? ((float)heat - 199.0f) / 375.0f : 1.0f;
    return within(all * back, 1.0f) * FULL;
}
