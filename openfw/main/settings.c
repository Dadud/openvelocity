/*
 * Settings that survive power-off. Written from scratch.
 *
 * Two flash pages the stock program never uses hold a log of 128-byte records. Saving adds
 * a record; the newest good one counts. Losing power while saving loses that save only.
 * Stock's own settings stay as they are, so going back to stock brings them back.
 */
#include "controls.h"
#include "settings.h"
#include "start.h"

#define LOG 0x0803E000u
#define SLOTS 32u
#define PAGE_SLOTS 16u         /* a flash page is 2 KB */
#define MAGIC 0x564Fu          /* "OV" */
#define SAVE_AFTER_MS 2000u

/* Flash is written 16 bits at a time, whatever is in the record. */
typedef u16 __attribute__((may_alias)) half;

struct record {
    u16 magic, zero;
    u32 number;
    struct settings settings;
    u8 spare[4];
    u32 check;
};
_Static_assert(sizeof(struct record) == 128, "records fill a page exactly");

#define SCREEN_JOBS {PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT, E2_LEFT, E2_RIGHT, A_BUTTON, B_BUTTON}
static const struct settings defaults = {
    .version = SETTINGS_VERSION,
    .brightness = 100,
    .ways = {{SELECT_BUTTON, SCREEN_JOBS}, {0, SCREEN_JOBS}, {0, SCREEN_JOBS}},
    /* stock's lowest strengths */
    .profiles = {{900, 25, 25, 25, 100, {0, 0}}, {900, 25, 25, 25, 100, {0, 0}},
                 {900, 25, 25, 25, 100, {0, 0}}, {900, 25, 25, 25, 100, {0, 0}}},
};

struct settings settings;
static struct record saving;
static u32 position, number;   /* where the next record goes, and its number */
static u32 wait, written, attempts; /* halfwords of `saving` already in flash */
static u8 busy;

static const volatile u16 *slot(u32 n) { return (const volatile u16 *)(LOG + sizeof(struct record) * n); }

static u32 crc32(const u8 *bytes, u32 length)
{
    u32 crc = 0xFFFFFFFFu, i;

    while (length--) {
        crc ^= *bytes++;
        for (i = 0; i < 8; i++)
            crc = crc >> 1 ^ (crc & 1u ? 0xEDB88320u : 0);
    }
    return ~crc;
}

static int is_job(u32 job) { return job <= GAME_BUTTONS || (job >= FIRST_MEDIA && job <= LAST_MEDIA); }

static int way_allowed(const struct way *w, u32 which)
{
    struct keys seen = {{0, 0}};
    u32 i;

    if (w->opener && !(which == BY_TOGGLE ? is_toggle(w->opener) : is_button(w->opener)))
        return 0;
    add(&seen, w->opener);
    for (i = 0; i < ROLES; i++) {
        u32 control = w->jobs[i];

        if (!control)
            continue;
        if ((!is_button(control) && !is_dial(control)) || has(&seen, control))
            return 0; /* one control can't do two things */
        add(&seen, control);
    }
    return 1;
}

static int binds_allowed(const struct settings *s)
{
    struct keys seen = {{0, 0}};
    u32 i;

    for (i = 0; i < BINDS; i++) {
        const struct bind *b = &s->binds[i];

        if (!b->control) {
            if (b->quick || b->slow)
                return 0;
            continue;
        }
        if (b->control > CONTROLS || has(&seen, b->control) || !is_job(b->slow) ||
            !(is_job(b->quick) || (b->quick == USUAL_JOB && b->slow)))
            return 0;
        /* No long press for a dial, a toggle, or a control that already waits for the screen. */
        if (b->slow && (!is_button(b->control) || b->control == s->ways[BY_LONG].opener ||
                        b->control == s->ways[BY_DOUBLE].opener))
            return 0;
        if (b->control == s->ways[BY_TOGGLE].opener)
            return 0;
        add(&seen, b->control);
    }
    return 1;
}

static int allowed(const struct settings *s)
{
    u32 i;

    if (s->version != SETTINGS_VERSION || s->active >= PROFILES || s->zero ||
        s->brightness < 10u || s->brightness > 100u || !is_job(s->power_tap))
        return 0;
    for (i = 0; i < WAYS; i++)
        if (!way_allowed(&s->ways[i], i))
            return 0;
    if (s->ways[BY_LONG].opener && s->ways[BY_LONG].opener == s->ways[BY_DOUBLE].opener)
        return 0;
    if (!binds_allowed(s))
        return 0;
    for (i = 0; i < PROFILES; i++) {
        const struct profile *p = &s->profiles[i];

        if (p->rotation < 90u || p->rotation > 2600u || p->force > 100u || p->spring > 100u ||
            p->damper > 100u || p->smoothing > 100u || p->zero[0] || p->zero[1])
            return 0;
    }
    return 1;
}

static void read_slot(u32 n, struct record *r)
{
    half *to = (half *)r;
    u32 i;

    for (i = 0; i < sizeof *r / 2u; i++)
        to[i] = slot(n)[i];
}

static int good(u32 n, struct record *r)
{
    read_slot(n, r);
    return r->magic == MAGIC && r->check == crc32((const u8 *)r, sizeof *r - 4u) && allowed(&r->settings);
}

static int blank(u32 first, u32 count)
{
    const volatile u16 *at = slot(first), *end = slot(first + count);

    while (at < end)
        if (*at++ != 0xFFFFu)
            return 0;
    return 1;
}

static void flash_do(u32 mode)
{
    FLASH_KEYR = 0x45670123u;
    FLASH_KEYR = 0xCDEF89ABu;
    while (FLASH_SR & 1u)
        ;
    FLASH_CR = mode;
}

static void flash_done(void)
{
    while (FLASH_SR & 1u)
        ;
    FLASH_CR = 0x80u; /* lock */
}

/* Move `position` to an empty slot. 0 if there is none we may use. */
static int make_room(void)
{
    while (position % PAGE_SLOTS && !blank(position, 1))
        position = (position + 1u) % SLOTS;
    if (position % PAGE_SLOTS || blank(position, PAGE_SLOTS))
        return 1;
    /* Only ever erase a page we wrote: its first record starts with our mark. */
    if (slot(position)[0] != MAGIC)
        return 0;
    WATCHDOG_KICK();
    flash_do(2u);
    FLASH_AR = (u32)slot(position);
    FLASH_CR = 0x42u;
    flash_done();
    return blank(position, PAGE_SLOTS);
}

void settings_load(void)
{
    struct record r;
    u32 n, found = 0;

    settings = defaults;
    for (n = 0; n < SLOTS; n++) {
        if (!good(n, &r) || (found && (s32)(r.number - number) < 0))
            continue;
        found = 1;
        settings = r.settings;
        number = r.number;
        position = n;
    }
    if (found) {
        position = (position + 1u) % SLOTS;
        number++;
    }
    make_room();
}

void settings_changed(void)
{
    wait = SAVE_AFTER_MS;
    attempts = 3;
}

int settings_replace(const u8 *bytes)
{
    struct settings s;
    u32 i, same = 1;

    for (i = 0; i < sizeof s; i++) {
        ((u8 *)&s)[i] = bytes[i];
        same &= bytes[i] == ((u8 *)&settings)[i];
    }
    if (!allowed(&s))
        return 0;
    if (!same) {
        settings = s;
        controls_reset();
        settings_changed();
    }
    return 1;
}

static void save_start(void)
{
    u32 i;

    if (!make_room())
        return;
    for (i = 0; i < sizeof saving; i++)
        ((u8 *)&saving)[i] = 0;
    saving.magic = MAGIC;
    saving.number = number;
    saving.settings = settings;
    saving.check = crc32((const u8 *)&saving, sizeof saving - 4u);
    written = 0;
    busy = 1;
}

/* One halfword, about 50 us, so the force and USB links never wait long. */
static void save_step(void)
{
    struct record r;

    if (written < sizeof saving / 2u) {
        flash_do(1u);
        *(volatile u16 *)(LOG + sizeof saving * position + 2u * written) = ((half *)&saving)[written];
        flash_done();
        written++;
        return;
    }
    busy = 0;
    if (good(position, &r) && r.number == number)
        number++;
    else if (attempts && --attempts)
        wait = wait ? wait : 1u;
    position = (position + 1u) % SLOTS;
}

void settings_poll(void)
{
    if (busy)
        save_step();
    else if (wait && !--wait)
        save_start();
}

void settings_flush(void)
{
    while (busy || wait) {
        if (!busy)
            wait = 1;
        settings_poll();
    }
}
