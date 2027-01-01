/*
 * Force feedback: passes a game's effects on to the stock motor chip, which plays them.
 * Written from scratch; the messages are described in docs/firmware/part4-main.md.
 *
 * Unlike stock, this never asks the motor chip to pick a slot. It hands out the numbers
 * itself, so the two can't disagree about which effect is which.
 */
#include "force.h"

/* report numbers, from the game and on to the motor chip */
enum { SET_EFFECT = 1, ENVELOPE, CONDITION, PERIODIC, CONSTANT, RAMP, OPERATION = 10, FREE, CONTROL, GAIN };
enum { START = 1, SOLO, STOP };

#define BODY 21u
#define QUEUE 16u
#define MOST_AT_ONCE 6u    /* messages one request can add */
#define RETRY_MS 10u
#define GIVE_UP 20u        /* tries */
#define REPEAT_MS 50u
#define LEVEL_MAX 10000u
#define NO_END 0x7FFFu     /* a duration that never runs out */

static u8 queue[QUEUE][BODY];
static u8 first, waiting;          /* the oldest message, and how many there are */
static u8 counter, tries, linked, turn;
static u32 sent_at;

static struct {
    u8 used, stretched;            /* stretched: the motor chip changed its stored duration */
    u8 written;                    /* bit n: report n has put values in this slot */
    u8 settings[14];               /* the last "set effect" report */
    u8 level[2];                   /* the last constant force */
} slots[EFFECTS + 1u];
static u8 loaded[5] = {6, 0, 2, 0, 0};

static u32 get16(const u8 *b) { return b[0] | (u32)b[1] << 8; }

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

static void start(u32 slot, u32 how, u32 repeats)
{
    u32 duration = get16(slots[slot].settings + 3);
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
    u32 i, slot;

    if (!linked || !length || report[0] >= sizeof lengths || !lengths[report[0]] ||
        length < lengths[report[0]] || !force_room())
        return;
    length = lengths[report[0]];
    for (i = 0; i < length; i++)
        body[i] = report[i];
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
        put(body, length);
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
        for (i = 0; i < sizeof slots[slot].settings; i++)
            slots[slot].settings[i] = body[i];
        slots[slot].stretched = 0;
        break;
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
        else if (body[2] == STOP)
            put(body, length);
        return;
    }
    if (body[0] == CONSTANT) {
        slots[slot].level[0] = body[2];
        slots[slot].level[1] = body[3];
    }
    slots[slot].written |= (u8)(1u << body[0]);
    put(body, length);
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
        if (slots[turn].used && slots[turn].settings[2] == 1u && slots[turn].written & 1u << CONSTANT) {
            u8 body[4] = {CONSTANT, turn, slots[turn].level[0], slots[turn].level[1]};

            put(body, sizeof body);
            return;
        }
    }
}

/* The motor chip handles one frame at a time, so each waits for the last one's answer. */
int force_frame(u8 *out, u32 now)
{
    u32 i;

    if (!waiting && linked && now - sent_at >= REPEAT_MS)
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
