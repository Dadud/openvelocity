/*
 * Force feedback: passes a game's effects on to the stock motor chip, which plays them.
 * Written from scratch; the messages are described in docs/firmware/part4-main.md.
 *
 * Unlike stock, this never asks the motor chip to pick a slot. It hands out the numbers
 * itself, so the two can't disagree about which effect is which.
 *
 * The motor program plays some effects differently from what the standard says (EV-241, EV-242).
 * `corrected` and `periodic` make up for that, and never ask for more than the game did.
 */
#include "force.h"

/* report numbers, from the game and on to the motor chip */
enum { SET_EFFECT = 1, ENVELOPE, CONDITION, PERIODIC, CONSTANT, RAMP, OPERATION = 10, FREE, CONTROL, GAIN };
enum { START = 1, SOLO, STOP };
/* kinds of effect */
enum { SQUARE = 3, SAW_UP = 6, SAW_DOWN, DAMPER = 9, FRICTION = 11 };

#define BODY 21u
#define QUEUE 16u
#define MOST_AT_ONCE 8u    /* messages one request can add */
#define RETRY_MS 10u
#define GIVE_UP 20u        /* tries */
#define REPEAT_MS 50u
#define LEVEL_MAX 10000u
#define NO_END 0x7FFFu     /* a duration that never runs out */

static u8 queue[QUEUE][BODY];
static u8 first, waiting;          /* the oldest message, and how many there are */
static u8 counter, tries, linked, turn;
static u32 sent_at;

/* A condition has a report for each axis. */
enum { CONDITION_X, CONDITION_Y, ENVELOPE_LEVELS, WAVE, STEADY, RAMP_LEVELS, KINDS };
#define LEVEL_LENGTH 15u

static struct {
    u8 used, playing, stretched;            /* stretched: the motor chip changed its stored duration */
    u8 written;                    /* bit n: report n has put values in this slot */
    u8 settings[14];               /* the last "set effect" report */
    u8 kind, gain;                 /* as the game said */
    u8 kept, stale;                /* bit n: levels[n] holds a report, and the overall gain changed since it was sent */
    u8 levels[KINDS][LEVEL_LENGTH]; /* the last report of each kind that says how strong, as the game sent it */
} slots[EFFECTS + 1u];
static u8 loaded[5] = {6, 0, 2, 0, 0};
static u8 overall = 0xFF;          /* the game's overall gain. */
static u8 even;                    /* undo the motor program's bend for constant forces */
static u8 told[FORCE_TOLD] = {1};  /* 1, type, axes, direction (2), the effect's gain, overall gain, and since the last look: strongest level (2),
                                      constant forces in steps of 4, 255 at most */
static u32 updates;

static u32 get16(const u8 *b) { return b[0] | (u32)b[1] << 8; }
static void set16(u8 *b, u32 value) { b[0] = (u8)value; b[1] = (u8)(value >> 8); }

/* ---- queue --------------------------------------------------------------------------- */

/*
 * Games update effects faster than the link carries messages. A newer value replaces a
 * waiting one, unless something in between depends on the order.
 */
static u8 *place(const u8 *body)
{
    u32 i = waiting, oldest = tries ? 1u : 0;

    if (body[0] >= SET_EFFECT && body[0] <= RAMP)
        while (i-- > oldest) {
            u8 *m = queue[(first + i) % QUEUE];

            if (m[0] == body[0] && m[1] == body[1] && (m[0] != CONDITION || m[2] == body[2]))
                return m;
            if (m[0] == FREE || m[0] == CONTROL || (m[0] == OPERATION && m[1] == body[1]))
                break;
        }
    if (waiting >= QUEUE)
        return 0;
    return queue[(first + waiting++) % QUEUE];
}

static void put(const u8 *body, u32 length)
{
    u8 *m = place(body);
    u32 i;

    for (i = 0; m && i < BODY; i++)
        m[i] = i < length ? body[i] : 0;
}

static void put2(u32 a, u32 b)
{
    u8 body[2] = {(u8)a, (u8)b};

    put(body, sizeof body);
}

int force_room(void) { return waiting <= QUEUE - MOST_AT_ONCE; }

int force_waiting(void) { return waiting; }

void force_reset(void)
{
    u32 i;

    for (i = 0; i <= EFFECTS; i++)
        slots[i].used = slots[i].written = slots[i].settings[0] = 0;
    waiting = tries = 0;
    overall = 0xFF;
    if (!linked)
        return;
    /* Twice: if our counter happens to match its last one, it skips the first. */
    put2(CONTROL, 4);   /* forget all effects */
    put2(CONTROL, 4);
    put2(CONTROL, 6);   /* not paused */
    put2(CONTROL, 1);   /* enabled */
    put2(GAIN, 0xFF);
}

void force_link(u32 up)
{
    if (up == linked)
        return;
    linked = (u8)up;
    force_reset();
}

/* ---- from the game ------------------------------------------------------------------- */

/* The motor program swaps the two saw waves. Its friction takes drag away instead of adding some, its damper adds. */
static u32 corrected(u32 kind)
{
    return kind == SAW_UP ? SAW_DOWN : kind == SAW_DOWN ? SAW_UP : kind == FRICTION ? DAMPER : kind;
}

static void weaken(u8 *value, u32 slot)
{
    s32 was = (s16)get16(value);

    set16(value, (u32)(was * (s32)(slots[slot].gain * (u32)overall) / (255 * 255)));
}

/*
 * Stock's motor program gives each constant force 1.5 times its share up to half of full, and only half as much for every step above,
 * so changes under a heavy load shrink to a third (EV-392). Asking for less here makes a straight line to the same top.
 */
static void straighten(u8 *value)
{
    s32 was = (s16)get16(value), size = was < 0 ? -was : was;

    size = size > (s32)LEVEL_MAX ? (s32)LEVEL_MAX : size;
    size = size <= 7500 ? size * 2 / 3 : 2 * size - 10000;
    set16(value, (u32)(was < 0 ? -size : size));
}

/*
 * The motor program follows an effect's own gain for constant forces and springs only, and the overall gain never
 * (EV-351). So each effect goes out with full gain, and its levels carry both. It also doubles the offset of every wave, and the whole square wave.
 */
static void send_level(u32 slot, u32 kind)
{
    /* bit n: the n-th 16-bit value of this report is a strength */
    static const u8 scaled[KINDS] = {0x06, 0x06, 0x03, 0x03, 0x01, 0x03};
    u8 body[LEVEL_LENGTH];
    u32 i, first_value = kind <= CONDITION_Y ? 3u : 2u;

    for (i = 0; i < sizeof body; i++)
        body[i] = slots[slot].levels[kind][i];
    slots[slot].stale &= (u8)~(1u << kind);
    for (i = 0; i < 3u; i++)
        if (scaled[kind] >> i & 1u)
            weaken(body + first_value + 2u * i, slot);
    if (kind == STEADY && even)
        straighten(body + 2);
    if (kind == WAVE) {
        if (slots[slot].kind == SQUARE)
            set16(body + 2, get16(body + 2) / 2u);
        set16(body + 4, (u32)((s32)(s16)get16(body + 4) / 2));
    }
    put(body, sizeof body);
}

void force_even(u32 on)
{
    u32 i;

    if (on == even)
        return;
    even = (u8)on;
    for (i = 1; i <= EFFECTS; i++)
        slots[i].stale |= slots[i].kept & 1u << STEADY;
}

static void keep_level(u32 slot, u32 kind, const u8 *body)
{
    u32 i;

    for (i = 0; i < LEVEL_LENGTH; i++)
        slots[slot].levels[kind][i] = body[i];
    slots[slot].kept |= (u8)(1u << kind);
    send_level(slot, kind);
}

/* After a change of the overall gain: send the levels once more, one at a time. 1 if one went out. */
static int refresh(void)
{
    u32 i, kind;

    for (i = 1; i <= EFFECTS; i++)
        for (kind = 0; slots[i].used && kind < KINDS; kind++)
            if (slots[i].stale >> kind & 1u) {
                send_level(i, kind);
                return 1;
            }
    return 0;
}

static void start(u32 slot, u32 how, u32 repeats)
{
    u32 duration = get16(slots[slot].settings + 3), i;
    u8 body[4] = {OPERATION, (u8)slot, (u8)how, (u8)repeats};

    if (!slots[slot].settings[0])
        return; /* nothing to play yet */
    /*
     * The motor chip multiplies its stored duration by the repeat count, every time. Send
     * the original again first, or a second start would run longer than the first.
     */
    if (slots[slot].stretched)
        put(slots[slot].settings, sizeof slots[slot].settings);
    if (repeats != 0xFFu && repeats * duration >= NO_END)
        body[3] = duration == NO_END ? 1 : 0xFF;
    slots[slot].stretched = body[3] > 1u;
    if (how == SOLO)
        for (i = 1; i <= EFFECTS; i++)
            slots[i].playing = 0;
    slots[slot].playing = 1;
    put(body, sizeof body);
}

static void free_slot(u32 slot)
{
    u8 stop[3] = {OPERATION, (u8)slot, STOP};
    u32 i;

    if (!slot || slot > EFFECTS || !slots[slot].used)
        return;
    slots[slot].used = slots[slot].settings[0] = 0;
    for (i = 1; i <= EFFECTS && !slots[i].used; i++)
        ;
    if (i <= EFFECTS) {
        put(stop, sizeof stop);
        return;
    }
    put2(FREE, 0xFF); /* that was the last one: clean everything */
    for (i = 1; i <= EFFECTS; i++)
        slots[i].written = 0;
}

void force_report(const u8 *report, u32 length)
{
    /* length of each report we pass on, by number; 0 for the rest */
    static const u8 lengths[14] = {0, 18, 10, 15, 10, 4, 6, 0, 0, 0, 4, 2, 2, 2};
    u8 body[BODY];
    u32 i, slot, regained;

    if (!linked || !length || report[0] >= sizeof lengths || !lengths[report[0]] ||
        length < lengths[report[0]] || !force_room())
        return;
    length = lengths[report[0]];
    for (i = 0; i < BODY; i++)
        body[i] = i < length ? report[i] : 0;
    slot = body[1];

    switch (body[0]) {
    case FREE:
        if (slot != 0xFFu)
            free_slot(slot);
        else
            for (i = 1; i <= EFFECTS; i++)
                free_slot(i);
        return;
    case CONTROL:
        if (slot == 4u)
            force_reset();
        else if (slot && slot <= 6u)
            put(body, length);
        return;
    case GAIN:
        if (overall != body[1]) {
            overall = body[1];
            for (i = 1; i <= EFFECTS; i++)
                slots[i].stale = slots[i].kept;
        }
        return;
    }

    /* The rest name a slot. The motor chip doesn't check it, so a bad one must stop here. */
    if (!slot || slot > EFFECTS || !slots[slot].used)
        return;
    switch (body[0]) {
    case SET_EFFECT:
        if (!body[2] || body[2] > EFFECT_TYPES)
            return;
        if (!get16(body + 3) || get16(body + 3) > NO_END) { /* 0 also means endless */
            body[3] = (u8)NO_END;
            body[4] = NO_END >> 8;
        }
        slots[slot].kind = told[1] = body[2];
        told[2] = body[11];
        told[3] = body[12];
        told[4] = body[13];
        told[5] = body[9];
        regained = slots[slot].gain != body[9];
        slots[slot].gain = body[9];
        body[9] = 0xFF;
        body[2] = (u8)corrected(body[2]);
        for (i = 0; i < sizeof slots[slot].settings; i++)
            slots[slot].settings[i] = body[i];
        slots[slot].stretched = 0;
        slots[slot].written |= (u8)(1u << SET_EFFECT);
        put(body, length);
        for (i = 0; regained && i < KINDS; i++)
            if (slots[slot].kept >> i & 1u)
                send_level(slot, i);
        return;
    case CONDITION:
        body[2] &= 0x0Fu; /* the axis */
        if (body[2] > 1u)
            return;
        /* Both saturations and the dead band. Windows writes -1 for a value out of range. */
        for (i = 9; i < 15u; i += 2)
            if (get16(body + i) > LEVEL_MAX) {
                body[i] = (u8)LEVEL_MAX;
                body[i + 1] = LEVEL_MAX >> 8;
            }
        break;
    case OPERATION:
        if (body[2] == START || body[2] == SOLO)
            start(slot, body[2], body[3]);
        else if (body[2] == STOP) {
            slots[slot].playing = 0;
            put(body, length);
        }
        return;
    }
    if (body[0] == CONSTANT) {
        s32 level = (s16)get16(body + 2);

        if (level < 0)
            level = -level;
        if (level > (s32)get16(told + 7))
            set16(told + 7, (u32)level);
        updates++;
    }
    slots[slot].written |= (u8)(1u << body[0]);
    keep_level(slot, body[0] == CONDITION ? CONDITION_X + body[2] : body[0] == ENVELOPE ? ENVELOPE_LEVELS :
                     body[0] == PERIODIC ? WAVE : body[0] == CONSTANT ? STEADY : RAMP_LEVELS, body);
}

void force_create(u32 type)
{
    static const u8 again[] = {ENVELOPE, CONDITION, PERIODIC, RAMP};
    u32 slot, i, room = 0;

    loaded[1] = 0;
    loaded[2] = 3; /* can't */
    if (type && type <= EFFECT_TYPES && linked && force_room()) {
        loaded[2] = 2; /* full */
        for (slot = 1; slot <= EFFECTS && slots[slot].used; slot++)
            ;
        if (slot <= EFFECTS) {
            loaded[1] = (u8)slot;
            loaded[2] = 1;
            slots[slot].used = 1;
            slots[slot].playing = 0;
            slots[slot].kind = (u8)type;
            slots[slot].gain = 0xFF;
            slots[slot].kept = slots[slot].stale = 0;
            /* Clear what the slot's last owner left behind. Constant shares periodic's field. */
            if (slots[slot].written & 1u << CONSTANT)
                slots[slot].written |= 1u << PERIODIC;
            for (i = 0; i < sizeof again; i++) {
                u8 body[3] = {again[i], (u8)slot, 0};

                if (!(slots[slot].written & 1u << again[i]))
                    continue;
                put(body, sizeof body);
                if (again[i] == CONDITION) {
                    body[2] = 1;
                    put(body, sizeof body);
                }
            }
            slots[slot].written = 0;
        }
    }
    for (i = 1; i <= EFFECTS; i++)
        room += slots[i].used ? 0 : 60u;
    loaded[3] = (u8)room;
    loaded[4] = (u8)(room >> 8);
}

const u8 *force_loaded(void) { return loaded; }

/* For the app, so that a weak force can be traced: did the game ask for little, or did we pass on little? */
void force_told(u8 *out)
{
    u32 i;

    told[6] = overall;
    for (i = 0; i < FORCE_TOLD; i++)
        out[i] = told[i];
    out[9] = (u8)(updates / 4u > 255u ? 255u : updates / 4u);
    told[7] = told[8] = 0;
    updates = 0;
}

/* Games steer the wheel with constant forces that never run out. The rest is too short or too small to show. */
u32 force_level(void)
{
    s32 sum = 0;
    u32 i;

    for (i = 1; i <= EFFECTS; i++)
        if (slots[i].used && slots[i].playing && slots[i].kept >> STEADY & 1u && slots[i].settings[2] == 1u &&
            get16(slots[i].settings + 3) == NO_END) {
            u8 level[2] = {slots[i].levels[STEADY][2], slots[i].levels[STEADY][3]};

            weaken(level, i);
            sum += (s16)get16(level);
        }
    return (u32)(sum < 0 ? -sum : sum);
}

/* ---- to the motor chip --------------------------------------------------------------- */

/*
 * Nothing in a force message tells the motor chip that it arrived damaged. So while the game is
 * quiet, send its constant forces again, one at a time: a wrong one can't stay.
 */
static void repeat(void)
{
    u32 i;

    for (i = 0; i < EFFECTS; i++) {
        turn = (u8)(turn % EFFECTS + 1u);
        if (slots[turn].used && slots[turn].settings[2] == 1u && slots[turn].kept & 1u << STEADY) {
            send_level(turn, STEADY);
            return;
        }
    }
}

/* The motor chip handles one frame at a time, so each waits for the last one's answer. */
int force_frame(u8 *out, u32 now)
{
    u32 i;

    if (!waiting && linked && !refresh() && now - sent_at >= REPEAT_MS)
        repeat();
    if (!waiting || (tries && now - sent_at < RETRY_MS))
        return 0;
    if (tries >= GIVE_UP)
        force_reset(); /* it may have missed something: start clean */
    if (!tries)
        counter++;     /* a new value is what makes the motor chip act */
    tries++;
    sent_at = now;
    out[0] = 0x1E;
    out[1] = 0x03;
    out[2] = counter;
    for (i = 0; i < BODY; i++)
        out[3 + i] = queue[first][i];
    return 1;
}

void force_confirmed(void)
{
    if (!tries)
        return;
    first = (u8)((first + 1u) % QUEUE);
    waiting--;
    tries = 0;
}
