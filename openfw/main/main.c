/*
 * OpenVelocity main-chip firmware. Written from scratch; contains no vendor code.
 *
 * Collects the controls from the motor chip, the radio and the base's own buttons, and
 * presents them to a computer as a USB game controller. Computers only: a console needs
 * the vendor's authentication, which this firmware leaves alone.
 * Hardware facts come from docs/firmware/part4-main.md.
 *
 * Rules this program must keep:
 *  1. There is always a way back into the loader: the 67 64 command, View and Menu held at
 *     power-on, three starts in a row that each last under ten seconds, or a damaged program
 *     (recovery.c).
 *  2. Force needs a live computer: with USB gone or asleep, every effect is dropped and every
 *     strength sent is 0. Only the end stops remain, limited as in stock. Force comes back
 *     gradually.
 *  3. No interrupts, and nothing in the main loop waits. A hang trips the watchdog.
 *  4. Only documented STM32F103 features at 72 MHz.
 */
#include "controls.h"
#include "display.h"
#include "force.h"
#include "recovery.h"
#include "settings.h"
#include "start.h"
#include "usb.h"

#define COUNTS_PER_DEGREE_X2 91    /* 45.5 position counts per degree */

/* ---- time --------------------------------------------------------------------------- */

static u32 now_ms;
static int crystal; /* 0: running at 64 MHz on the internal clock, which can't do USB */

static u16 now_us(void) { return (u16)TIM_CNT(TIM2); }

void wait_ms(u32 ms)
{
    while (ms--) {
        u16 start = now_us();

        WATCHDOG_KICK();
        while ((u16)(now_us() - start) < 1000u)
            ;
    }
}

/* ---- pins --------------------------------------------------------------------------- */

#define POWER_LED (1u << 10)       /* port A, through its pull resistor */
#define MOTOR_POWER (1u << 8)      /* port A */
#define PA4_RAIL (1u << 4)         /* port A, on whenever the wheel is */
#define RADIO_RESET (1u << 14)     /* port B, high while starting */

static void pins_init(void)
{
    RCC_AHBENR |= 1u;
    RCC_APB2ENR = (1u << 14) | (1u << 9) | (1u << 4) | (1u << 3) | (1u << 2) | 1u;
    RCC_APB1ENR = (1u << 28) | (1u << 27) | (1u << 18) | 1u; /* power, backup, USART3, TIM2 */

    TIM_PSC(TIM2) = crystal ? 71u : 63u; /* one count per microsecond */
    TIM_ARR(TIM2) = 0xFFFFu;
    TIM_EGR(TIM2) = 1u;
    TIM_CR1(TIM2) = 1u;

    AFIO_MAPR = 1u << 2; /* USART1 on PB6 and PB7 */
    /* Everything off, pull-ups on the buttons, pull-down on the power light. */
    GPIO_ODR(GPIOA) = 0x0083u;
    GPIO_ODR(GPIOB) = 0x4883u;
    GPIO_ODR(GPIOC) = 0x0030u;
    GPIO_CRL(GPIOA) = 0x80034488u; /* PA0, PA1, PA7 buttons, PA4 rail, PA5 analog */
    GPIO_CRH(GPIOA) = 0x44444833u; /* PA8 motor, PA9 low as in stock, PA10 power light, PA11/12 USB */
    GPIO_CRL(GPIOB) = 0x8B444488u; /* PB0 Menu, PB6/7 motor link */
    GPIO_CRH(GPIOB) = 0x43448B44u; /* PB10/11 radio link, PB14 radio reset */
    GPIO_CRL(GPIOC) = 0x44884444u; /* PC4 View, PC5 Share */
}

static void adc_init(void)
{
    RCC_CFGR |= 2u << 14; /* 12 MHz */
    ADC1_CR2 = 1u;
    wait_ms(1);
    ADC1_CR2 |= 1u << 3;
    while (ADC1_CR2 & (1u << 3))
        ;
    ADC1_CR2 |= 1u << 2;
    while (ADC1_CR2 & (1u << 2))
        ;
    ADC1_SMPR2 = 7u << 15;
    ADC1_SQR3 = 5u; /* PA5, near 0 while the power button is held */
    ADC1_CR2 = (7u << 17) | (1u << 20) | 1u;
}

static u32 power_button_level(void)
{
    ADC1_CR2 |= 1u << 22;
    while (!(ADC1_SR & 2u))
        ;
    return ADC1_DR & 0xFFFu;
}

/* ---- back to the loader ------------------------------------------------------------- */

/* The motor chip only passes the message below on and keeps its force until our restart cuts its power, so the
 * effects go first. Without an answer we go anyway. */
static int let_go(void)
{
    static u32 since;

    if (!since) {
        force_reset();
        since = now_ms;
    }
    return !force_waiting() || now_ms - since >= 20u;
}

static void enter_loader(void)
{
    static const u8 message[3] = {0x36, 0x02, 0x03};
    u32 i;

    usb_stop();
    settings_flush();
    /* The panel restarts into its loader on this, as with stock. */
    DMA_CCR(4) = 0;
    USART_CR3(USART1) = 0;
    wait_ms(3);
    for (i = 0; i < sizeof message; i++) {
        u16 start = now_us();

        while (!(USART_SR(USART1) & 0x80u) && (u16)(now_us() - start) < 1000u)
            ;
        USART_DR(USART1) = message[i];
    }
    wait_ms(90);
    save_loader_request();
    BKP_DR1 = 0;
    restart();
}

/* ---- serial links ------------------------------------------------------------------- */

static u8 motor_rx[256], radio_rx[256], motor_tx[FORCE_FRAME], rim_tx[20];
static u8 motor_start, radio_start;
static u8 status[30], status_ok;   /* last good frame from the motor chip */
static u8 rim[21], pedals[12], panel[10], accessories[10];
/* Stock forgets the rim after 15 settings without a word from it. */
#define RIM_GONE_MS 300u

static u32 status_time, rim_time, pedals_time, panel_time, accessories_time;

static u32 sum16(const u8 *bytes, u32 length)
{
    u32 sum = 0;

    while (length--)
        sum += *bytes++;
    return sum & 0xFFFFu;
}

static u32 get16(const u8 *bytes) { return bytes[0] | (u32)bytes[1] << 8; }

static void copy(u8 *to, const u8 *from, u32 length)
{
    while (length--)
        *to++ = *from++;
}

static void clear(u8 *to, u32 length)
{
    while (length--)
        *to++ = 0;
}

static void receive_ring(u32 channel, u32 usart, u8 *ring)
{
    DMA_CCR(channel) = 0;
    DMA_CPAR(channel) = usart + 4u;
    DMA_CMAR(channel) = (u32)ring;
    DMA_CNDTR(channel) = 256u;
    DMA_CCR(channel) = 0xA1u;
}

static void motor_link_init(void)
{
    USART_CR1(USART1) = 0;
    (void)USART_SR(USART1); /* clears an overrun */
    (void)USART_DR(USART1);
    USART_BRR(USART1) = crystal ? 18u : 16u; /* 4 Mbaud */
    USART_CR3(USART1) = 0xC0u;
    receive_ring(5, USART1, motor_rx);
    motor_start = 0;
    DMA_CCR(4) = 0;
    DMA_CPAR(4) = USART1 + 4u;
    DMA_CMAR(4) = (u32)motor_tx;
    DMA_CNDTR(4) = 0;
    USART_CR1(USART1) = 0x200Cu;
}

static void radio_link_init(void)
{
    USART_CR1(USART3) = 0;
    USART_BRR(USART3) = crystal ? 39u : 35u; /* 921600 baud from half the clock */
    USART_CR3(USART3) = 0x40u;
    receive_ring(3, USART3, radio_rx);
    radio_start = 0;
    DMA_CCR(2) = 0;
    DMA_CPAR(2) = USART3 + 4u;
    DMA_CMAR(2) = (u32)rim_tx;
    DMA_CNDTR(2) = 0;
    USART_CR3(USART3) = 0xC0u;
    USART_CR1(USART3) = 0x200Cu;
}

static void rim_send(u32 length)
{
    DMA_CCR(2) = 0;
    DMA_CNDTR(2) = length;
    DMA_CCR(2) = 0x91u;
}

/* The rim's lights, 200 times a second as stock does. The radio hands it to the rim (EV-374). */
#define RIM_COLOR_MS 5u
#define RIM_RED 0xEAu              /* stock's own yellow */
#define RIM_GREEN 0xEAu
#define RIM_BLUE 0u

static void rim_color(void)
{
    static u32 due;

    if (due) {
        due--;
        return;
    }
    due = RIM_COLOR_MS - 1u;
    clear(rim_tx, sizeof rim_tx);
    rim_tx[0] = 0x24;
    rim_tx[1] = 0x0F;
    rim_tx[2] = 2;
    rim_tx[3] = 1;
    rim_tx[4] = RIM_RED;
    rim_tx[5] = RIM_GREEN;
    rim_tx[6] = RIM_BLUE;
    rim_tx[7] = 0x55;
    rim_send(20);
}

/* Without this the rim blinks for a while after the base is off, as if it had lost it. */
static void rim_off(void)
{
    wait_ms(1); /* let the last color go out */
    clear(rim_tx, sizeof rim_tx);
    rim_tx[0] = 0x24;
    rim_tx[1] = rim_tx[2] = rim_tx[3] = 1;
    rim_tx[6] = 0x27; /* the sum */
    rim_send(12);
    wait_ms(30);      /* the rim asks the radio every 5 ms, and the radio loses its power next */
}

/* Between the starts of two messages to the motor chip. Stock leaves 0.4 ms (EV-226), and the motor chip looks for
 * one 18,000 times a second. A longer gap only makes the game's force late (EV-233). */
#define MOTOR_GAP_US 500u

static u16 motor_sent;
static u8 motor_rested = 1;

static void motor_send(u32 length)
{
    DMA_CCR(4) = 0;
    DMA_CNDTR(4) = length;
    DMA_CCR(4) = 0x91u;
    motor_sent = now_us();
    motor_rested = 0;
}

/* Call at least every 65 ms, or the microseconds come round again and it waits a little longer. */
static int motor_free(void)
{
    if (!motor_rested && (u16)(now_us() - motor_sent) >= MOTOR_GAP_US)
        motor_rested = 1;
    return motor_rested && !DMA_CNDTR(4);
}

/*
 * The motor chip's frames follow each other closely, so find them by header and checksum.
 * Its 3-byte "force message received" has neither, so it only counts between frames.
 */
static void motor_receive(void)
{
    u8 head = (u8)(256u - DMA_CNDTR(5)), frame[30], i, have;

    while ((have = (u8)(head - motor_start)) >= 3u) {
        u8 a = motor_rx[motor_start], b = motor_rx[(u8)(motor_start + 1u)];

        if (a == 0x1E && b == 0x03 && !motor_rx[(u8)(motor_start + 2u)]) {
            force_confirmed();
            motor_start = (u8)(motor_start + 3u);
            continue;
        }
        if (a == 0x25 && b == 0x01) {
            if (have < sizeof frame)
                break;
            for (i = 0; i < sizeof frame; i++)
                frame[i] = motor_rx[(u8)(motor_start + i)];
            if (sum16(frame, 28) == get16(frame + 28)) {
                copy(status, frame, sizeof frame);
                status_ok = 1;
                status_time = now_ms;
                motor_start = (u8)(motor_start + sizeof frame);
                continue;
            }
        }
        motor_start++;
    }
}

static void radio_frame(const u8 *f)
{
    if (f[0] == 0x24 && f[1] == 0x01 && (sum16(f, 14) & 0xFFu) == f[14]) {
        copy(rim, f, sizeof rim);
        rim_time = now_ms;
        controls_dials((s8)f[12], (s8)f[13]);
    }
    if (f[21] == 0x23 && (f[22] == 0x01 || f[22] == 0x11) && sum16(f + 21, 10) == get16(f + 31)) {
        copy(pedals, f + 21, sizeof pedals);
        pedals_time = now_ms;
    }
    if (f[33] == 0x80 && f[34] == 0x36 && sum16(f + 33, 8) == get16(f + 41)) {
        copy(panel, f + 33, sizeof panel);
        panel_time = now_ms;
    }
    if (f[53] == 2 || f[54] == 2) {
        copy(accessories, f + 45, sizeof accessories);
        accessories_time = now_ms;
    }
}

/* The radio's blocks carry no overall header: a pause of 100 us ends each 55-byte frame. */
static void radio_receive(void)
{
    static u8 seen;
    static u16 since;
    u8 head = (u8)(256u - DMA_CNDTR(3)), frame[55], i;

    if (head != seen) {
        seen = head;
        since = now_us();
        return;
    }
    if (head == radio_start || (u16)(now_us() - since) < 100u)
        return;
    if ((u8)(head - radio_start) >= sizeof frame) {
        for (i = 0; i < sizeof frame; i++)
            frame[i] = radio_rx[(u8)(head - sizeof frame + i)];
        radio_frame(frame);
    }
    radio_start = head;
}

/* A device that goes quiet must not leave a pedal or a button stuck. */
#define QUIET_MS 500u

static void drop_stale(void)
{
    if (status_ok && now_ms - status_time > 100u) {
        status_ok = 0;
        clear(status, sizeof status);
        motor_link_init();
        status_time = now_ms;
    }
    if (now_ms - rim_time > QUIET_MS)
        clear(rim, sizeof rim);
    if (now_ms - pedals_time > QUIET_MS)
        clear(pedals, sizeof pedals);
    if (now_ms - panel_time > QUIET_MS)
        clear(panel, sizeof panel);
    if (now_ms - accessories_time > QUIET_MS)
        clear(accessories, sizeof accessories);
}

#define ALIGNED 0x20u
#define ALIGNING 0x04u

#define SETTINGS_MS 20u
#define END_STOP_MAX 9500      /* stock's limit */
#define GENTLE_MS 20000u       /* a third of the end-stop torque this long after aligning. Stock: 2 s */

#define NEW_LIMIT_MS 3000u     /* and this long after the rotation setting changes */

static u32 aligned_ms;         /* how long the motor chip has known its position */
static u32 new_limit_ms;

/* Pushes back past the end of the rotation, harder the further it goes. */
static s32 end_stop(void)
{
    s32 limit = (s32)(profile()->rotation * COUNTS_PER_DEGREE_X2 / 4u) + 100;
    s32 position = (s32)(get16(status + 4) | get16(status + 6) << 16), over, torque;

    if (position > limit)
        over = position - limit;
    else if (position < -limit)
        over = -limit - position;
    else
        return 0;
    if (over > 2000)
        over = 2000; /* already far past the maximum below */
    torque = over * 57 / 10;
    if (torque > END_STOP_MAX)
        torque = END_STOP_MAX;
    if (aligned_ms < GENTLE_MS || new_limit_ms)
        torque /= 3;
    return position > 0 ? -torque : torque;
}

/*
 * With no hands on the wheel, a game's self-steering and its own delay can make the wheel swing from side to side, faster
 * and wider each time (EV-248). Nobody turns a wheel that far that often, so after the third such swing we
 * damp as much as the player could choose to, and after the sixth we also take half the force away. Two steps, because a hard drift
 * can look like this too and should keep its force (EV-357). It comes back slowly once the wheel is calm.
 */
#define SWING_TURN (4u * COUNTS_PER_DEGREE_X2 / 2u)   /* this far back counts as a change of direction */
#define SWING_SIZE (25u * COUNTS_PER_DEGREE_X2 / 2u)  /* a swing is at least this wide */
#define SWING_MS 300u                                 /* and takes at most this long */
#define SWING_CALM_MS 1000u
#define SWING_WILD 6u                                 /* swings until the force is halved too */

static u32 swinging;           /* ms until the wheel counts as calm */
static u32 wild;               /* damping alone was not enough */

static void swing_poll(void)
{
    static s32 furthest, last;
    static s32 way;            /* 1: towards larger positions, -1: smaller */
    static u32 since, seen;
    s32 position = (s32)(get16(status + 4) | get16(status + 6) << 16);

    if (swinging && !--swinging)
        wild = 0;
    if (!aligned_ms) {
        way = 0;
        swinging = seen = wild = 0;
        return;
    }
    since++;
    if (!way) {
        way = 1;
        furthest = last = position;
        return;
    }
    if ((position - furthest) * way >= 0) {
        furthest = position;
        return;
    }
    if ((furthest - position) * way < (s32)SWING_TURN)
        return;
    seen = (furthest - last) * way >= (s32)SWING_SIZE && since <= SWING_MS ? seen + 1u : 0;
    if (seen >= 3u)
        swinging = SWING_CALM_MS;
    if (seen >= SWING_WILD)
        wild = 1;
    last = furthest;
    furthest = position;
    way = -way;
    since = 0;
}

static void motor_settings(void)
{
    const struct profile *p = profile();
    static u32 level[3];           /* force, damper and spring as sent */
    const u32 chosen[3] = {wild ? p->force / 2u : p->force, swinging ? 100u : p->damper, p->spring};
    u32 i;
    u32 torque = (u32)end_stop(), sum;

    if (!usb_ready() || aligned_ms < SETTINGS_MS)
        level[0] = level[1] = level[2] = 0;
    else
        for (i = 0; i < 3; i++) /* up by 1% every 20 ms, down at once */
            level[i] = level[i] < chosen[i] && !(swinging && i == 1u) ? level[i] + 1u : chosen[i];

    motor_tx[1] = 0x01;
    motor_tx[2] = (u8)torque;
    motor_tx[3] = (u8)(torque >> 8);
    motor_tx[4] = (u8)p->rotation;
    motor_tx[5] = (u8)(p->rotation >> 8);
    motor_tx[7] = (u8)level[0];
    motor_tx[9] = (u8)level[1];
    motor_tx[10] = (u8)level[2];
    motor_tx[8] = p->smoothing ? p->smoothing : 1u; /* with 0 from power-on, stock's motor program never sets up its filter and lets no force through (EV-393) */
    motor_tx[15] = now_ms - rim_time < RIM_GONE_MS; /* a rim is there. Without one the motor program damps less (EV-389) */
    sum = sum16(motor_tx, 16);
    motor_tx[16] = (u8)sum;
    motor_tx[17] = (u8)(sum >> 8);
    motor_send(18);
}

static u32 settings_in;

/* Called all the time: a game's force goes out as soon as it is here and the motor chip had its pause. */
static void motor_force(void)
{
    if (aligned_ms && settings_in && motor_free() && force_frame(motor_tx, now_ms))
        motor_send(FORCE_FRAME);
}

/* Called every millisecond. */
static void motor_talk(void)
{
    static u32 rotation;
    u32 aligned = status_ok && status[2] & ALIGNED;

    if (rotation != profile()->rotation) {
        if (rotation) /* not at power-on */
            new_limit_ms = NEW_LIMIT_MS;
        rotation = profile()->rotation;
    } else if (new_limit_ms)
        new_limit_ms--;

    aligned_ms = aligned ? aligned_ms + 1u : 0;
    force_link(aligned);
    force_even(profile()->even);
    swing_poll();
    if (settings_in)
        settings_in--;
    if (settings_in || !motor_free())
        return;
    if (!aligned && status[2] & ALIGNING)
        return;
    clear(motor_tx, sizeof motor_tx);
    motor_tx[0] = 0x45;
    settings_in = SETTINGS_MS;
    if (aligned)
        motor_settings();
    else {
        motor_tx[1] = 0x0F; /* find the wheel's position */
        motor_send(4);
    }
}

/* ---- the base's own buttons --------------------------------------------------------- */

enum { VIEW, MENU, SHARE, GUIDE, POWER, SPARE, OWN_BUTTONS };
static const struct { u32 port; u8 pin; } own_pins[OWN_BUTTONS] = {
    {GPIOC, 4}, {GPIOB, 0}, {GPIOC, 5}, {GPIOA, 7}, {GPIOA, 0}, {GPIOA, 1},
};
static u32 pressed_now(u32 i) { return !(GPIO_IDR(own_pins[i].port) >> own_pins[i].pin & 1u); }

#define HOLD_MS 15u            /* after a change, ignore contact bounce for this long */

/* The power button works as in stock, which looks at it every millisecond (EV-226). */
#define POWER_ON_MS 250u       /* held this long, a game sees button 36 */
#define POWER_LET_GO_MS 50u    /* until this long after it is let go */
#define POWER_OFF_MS 3000u     /* held longer than this, the wheel switches off */
#define POWER_TAP_MS 20u       /* shorter is contact bounce, not a tap */

static u8 own[OWN_BUTTONS];
static u32 power_low;          /* ms in a row that it was pressed */

/* Returns 1 when the wheel should switch off. */
static int power_button_poll(void)
{
    static u32 differs;
    u32 now = pressed_now(POWER);

    if (now == own[POWER])
        differs = 0;
    else if (++differs >= (now ? POWER_ON_MS : POWER_LET_GO_MS)) {
        own[POWER] = (u8)now;
        differs = 0;
    }
    if (now)
        return ++power_low > POWER_OFF_MS;
    if (power_low >= POWER_TAP_MS && power_low < POWER_ON_MS)
        controls_power_tap(); /* does nothing unless the player gave it a job */
    power_low = 0;
    return 0;
}

/* Called every millisecond. */
static void own_buttons_poll(void)
{
    static u8 hold[OWN_BUTTONS];
    u32 i;

    for (i = 0; i < OWN_BUTTONS; i++) {
        if (i == POWER)
            continue;
        if (hold[i])
            hold[i]--;
        else if (pressed_now(i) != own[i]) {
            own[i] ^= 1u;
            hold[i] = HOLD_MS;
        }
    }
}

/* ---- control report ----------------------------------------------------------------- */

static u8 report[CONTROL_SIZE], sent[CONTROL_SIZE];

static u8 media[2] = {MEDIA_REPORT};

const u8 *usb_current(void) { return report; }
const u8 *usb_media(void) { return media; }

static void set_bit(u32 byte, u32 bit, u32 on)
{
    if (on)
        report[byte] |= (u8)(1u << bit);
}

static void put16(u32 at, u32 value)
{
    report[at] = (u8)value;
    report[at + 1] = (u8)(value >> 8);
}

static void raise16(u32 at, u32 value)
{
    if (value > get16(report + at))
        put16(at, value);
}

/* Left is positive in the motor chip's count and negative in the report. */
static u32 steering(void)
{
    s32 half = (s32)(profile()->rotation * COUNTS_PER_DEGREE_X2 / 4u);
    s32 position = (s32)(get16(status + 4) | get16(status + 6) << 16);

    if (!(status[2] & ALIGNED) || position == 0)
        return 0;
    if (position > half)
        return 0x8000u;
    if (position < -half)
        return 0x7FFFu;
    if (position > 0)
        return (u32)(-(position * 32767 / half) - 1);
    return (u32)(-position * 32767 / half);
}

/* A paddle's resting value is learned from four steady readings, its far end from use. */
struct paddle { u16 low, high, last; u8 steady; };
static struct paddle paddles[2];

static u32 paddle_value(struct paddle *p, u32 raw)
{
    s32 span, moved;

    if (!raw)
        return 0;
    if (p->steady < 4u) {
        s32 change = (s32)raw - p->last;

        p->steady = change < 15 && change > -15 ? (u8)(p->steady + 1u) : 0;
        p->last = (u16)raw;
        p->low = p->high = (u16)raw;
        return 0;
    }
    if (raw < p->low)
        p->low = (u16)raw;
    if (raw > p->high && raw < 0xF00u)
        p->high = (u16)raw;
    span = p->high - p->low;
    moved = (s32)raw - p->low - 40;
    if (span < 150 || moved < 0)
        return 0;
    if (moved >= span - 60)
        return 0xFFFFu;
    return (u32)moved * 0xFFFFu / (u32)(span - 60);
}

/* A dial click is short. Keep it pressed long enough for any game to notice. */
#define CLICK_MS 40u
#define TOGGLE_MS 50u

static u32 stretch(u32 i, u32 on)
{
    static u8 left[4];

    if (on)
        left[i] = CLICK_MS;
    else if (left[i])
        left[i]--;
    return left[i];
}

/* T1 to T5 are toggle switches: switching one on is a short press. */
static u32 toggles(u32 levels)
{
    static u8 left[5], was;
    u32 i, out = levels & ~0x1Fu;

    for (i = 0; i < 5; i++) {
        if (levels >> i & ~((u32)was >> i) & 1u)
            left[i] = TOGGLE_MS;
        if (left[i]) {
            left[i]--;
            out |= 1u << i;
        }
    }
    was = (u8)levels;
    return out;
}

static void accessory(const u8 *a, u32 type)
{
    if (type != 2u) /* a shifter or handbrake */
        return;
    if (a[1] & 4u) { /* H pattern: one bit per gear */
        report[38] |= (u8)(a[0] << 1);
        report[39] |= a[0] >> 7;
    } else if (a[1] & 8u) { /* handbrake */
        raise16(5, (u32)a[2] << 8 | a[3]);
    } else { /* forward and back */
        report[39] |= (u8)((a[1] >> 3) & 6u);
    }
    report[39] |= (u8)((a[1] & 1u) << 3);
}

static void hat(u32 pad)
{
    /* up, right, down, left are bits 0 to 3 */
    static const u8 position[16] = {0, 1, 3, 2, 5, 0, 4, 0, 7, 8, 0, 0, 6, 0, 0, 0};

    report[15] = position[pad];
}

/* Called every millisecond: the click lengths above count calls. */
static void report_build(void)
{
    const struct keys *game = controls_game();
    const u32 *bound = controls_buttons();
    u32 panel_bits, i, left, right;
    u32 r4 = game->w[0] >> 1 & 0xFFu, r5 = game->w[0] >> 9 & 0xFFu, r6 = (game->w[0] >> 17 & 0xFu) << 4;
    s8 e1 = (s8)rim[12], e2 = (s8)rim[13];

    if (!has(game, e1 < 0 ? E1_LEFT : E1_RIGHT))
        e1 = 0;
    if (!has(game, e2 < 0 ? E2_LEFT : E2_RIGHT))
        e2 = 0;

    clear(report, sizeof report);
    report[0] = CONTROL_REPORT;
    put16(1, steering());
    put16(7, get16(pedals + 4) | get16(status + 14));
    put16(9, get16(pedals + 6) | get16(status + 16));
    put16(11, get16(pedals + 8) | get16(status + 18));

    /* rim */
    e1 = stretch(0, e1 > 0) ? 1 : stretch(1, e1 < 0) ? -1 : 0;
    e2 = stretch(2, e2 > 0) ? 1 : stretch(3, e2 < 0) ? -1 : 0;
    report[16] = (u8)((r4 & 0x0Fu) | (r5 & 3u) << 4 | (r5 & 0xC0u));
    report[17] = (u8)((r4 >> 4 & 3u) | (r5 >> 3 & 1u) << 2 | (r5 >> 2 & 1u) << 3 |
                      (r5 >> 5 & 1u) << 4 | (r5 >> 4 & 1u) << 5);
    set_bit(17, 6, e1 < 0);
    set_bit(17, 7, e1 > 0);
    report[49] = (u8)((r5 >> 3 & 1u) | (r5 >> 2 & 1u) << 1 | (r5 >> 5 & 1u) << 2 |
                      (r5 >> 4 & 1u) << 3 | (r5 & 0xC0u));
    set_bit(49, 4, e1 < 0);
    set_bit(49, 5, e1 > 0);
    report[50] = (u8)((r4 >> 4 & 3u) | (r4 & 0x0Fu) << 2);
    report[52] = (u8)((r6 >> 4 & 1u) | (r6 >> 6 & 1u) << 1 | (r6 >> 7 & 1u) << 2 |
                      (r6 >> 5 & 1u) << 3);
    report[53] = (u8)((r4 >> 6 & 1u) << 5 | (r4 >> 7) << 6);
    hat(r6 >> 4 & 0xFu);

    /* the base's own buttons */
    set_bit(18, 0, has(game, FIRST_OWN + GUIDE));
    set_bit(18, 1, has(game, FIRST_OWN + VIEW));
    set_bit(18, 2, has(game, FIRST_OWN + SHARE));
    set_bit(18, 3, has(game, FIRST_OWN + MENU));
    set_bit(20, 3, own[POWER]);

    /* control panel, wired or by radio */
    panel_bits = toggles((game->w[0] >> FIRST_TOGGLE & 0x7Fu) | (game->w[1] & 3u) << 7);
    report[18] |= (u8)(panel_bits << 4);
    report[19] = (u8)(panel_bits >> 4 & 0x1Fu);
    for (i = 0; i < 3; i++) {
        s8 turn = (s8)(status[10 + i] | panel[4 + i]);

        /* bits 5, 6, then 8, 7, then 9, 10 counted from byte 19: stock's order */
        static const u8 up[3] = {5, 8, 9}, down[3] = {6, 7, 10};

        if (turn >= 2)
            set_bit(19u + up[i] / 8u, up[i] % 8u, 1);
        else if (turn < -1)
            set_bit(19u + down[i] / 8u, down[i] % 8u, 1);
    }

    /* analog paddles: raw positions, and shared with the clutch and Z axes */
    left = paddle_value(&paddles[0], get16(rim + 8));
    right = paddle_value(&paddles[1], get16(rim + 10));
    put16(21, left);
    put16(23, right);
    raise16(11, left);
    raise16(5, right);

    accessory(accessories, accessories[8]);
    accessory(accessories + 4, accessories[9]);
    accessory(status + 20, status[13] >> 4);
    accessory(status + 24, status[13] & 0x0Fu);

    /* Ours: buttons the stock program never reports. */
    set_bit(37, 0, own[SPARE]);
    set_bit(37, 1, e2 < 0);
    set_bit(37, 2, e2 > 0);

    for (i = 1; i <= GAME_BUTTONS; i++)
        if (bound[i >> 5] >> (i & 31u) & 1u)
            set_bit(i <= 36u ? 16u + (i - 1u) / 8u : 37u + (i - 37u) / 8u, i <= 36u ? (i - 1u) % 8u : (i - 37u) % 8u, 1);
}

/* Before the control report, which changes so often that this one might never get a turn. */
static void media_poll(void)
{
    static u8 media_sent;

    media[1] = (u8)controls_media();
    if (!usb_ready())
        media_sent = 0; /* a computer that just connected takes every key as released */
    else if (media[1] != media_sent && usb_send(media, sizeof media))
        media_sent = media[1];
}

static void report_poll(void)
{
    static int was_ready;
    static u32 sent_ms;
    u32 i;

    if (!was_ready)
        sent[0] = 0; /* a computer that just connected gets the current state */
    was_ready = usb_ready();
    if (!rim[0])
        clear((u8 *)paddles, sizeof paddles);
    report_build();
    for (i = 0; i < CONTROL_SIZE && report[i] == sent[i]; i++)
        ;
    if (i == CONTROL_SIZE && (!usb_idle() || now_ms - sent_ms < usb_idle()))
        return;
    if (usb_send(report, CONTROL_SIZE)) {
        copy(sent, report, CONTROL_SIZE);
        sent_ms = now_ms;
    }
}

/* ---- commands from the computer ----------------------------------------------------- */

static u8 loader_wanted;

void usb_received(const u8 *data, u32 length)
{
    if (length >= 2u && data[0] == COMMAND_REPORT && data[1] == 0x64)
        loader_wanted = 1;
    else
        force_report(data, length);
}

int usb_room(void) { return force_room(); }
void usb_create_effect(u32 type) { force_create(type); }
const u8 *usb_effect_created(void) { return force_loaded(); }
int usb_new_settings(const u8 *r) { return settings_replace(r + 1); }

const u8 *usb_settings(void)
{
    static u8 answer[1u + sizeof settings];

    answer[0] = SETTINGS_REPORT;
    copy(answer + 1, (const u8 *)&settings, sizeof settings);
    return answer;
}

/* A computer that leaves or falls asleep takes its effects with it. */
static void force_poll(void)
{
    static int was_ready;
    int ready = usb_ready();

    if (was_ready && !ready)
        force_reset();
    was_ready = ready;
}

/* ---- the wheel's screen ------------------------------------------------------------- */

/* 0 to 65535 as one of the bar's 100 pictures. */
static u32 bar(u32 at) { return 62u + get16(report + at) * 99u / 0xFFFFu; }

#define LIGHT_FALLS_MS 50u

/*
 * How hard the game pushes, on the ten lights of the dash: up at once, down one at a time. The last one, red, means the
 * game is at its limit, so the force can't follow it any further: turn the force down in the game.
 */
static void lights_poll(void)
{
    static u32 shown, held;
    u32 level = force_level(), count = level >= 9900u ? 10u : (level + 900u) / 1100u;

    if (count > 9u && level < 9900u)
        count = 9u;
    if (count >= shown || ++held >= LIGHT_FALLS_MS) {
        shown = count >= shown ? count : shown - 1u;
        held = 0;
    }
    display_lights(shown);
}

/* Called every millisecond, before the report is built. */
static void screen_poll(void)
{
    s32 wheel = (s16)get16(report + 1);

    struct keys held;
    u32 panel_now = status[8] | panel[2] | (u32)((status[9] | panel[3]) & 1u) << 8;

    held.w[0] = (u32)rim[4] << 1 | (u32)rim[5] << 9 | (u32)(rim[6] >> 4) << 17 | panel_now << FIRST_TOGGLE;
    held.w[1] = panel_now >> 7 | (u32)own[VIEW] << 2 | (u32)own[MENU] << 3 | (u32)own[SHARE] << 4 | (u32)own[GUIDE] << 5;
    controls_poll(&held);
    display_set(STEERING_DOT, (u32)(2101 + (wheel + 32768) * 91 / 65535));
    display_set(CLUTCH_BAR, bar(11));
    display_set(BRAKE_BAR, bar(9));
    display_set(THROTTLE_BAR, bar(7));
    display_set(FOURTH_BAR, 62);
    lights_poll();
    display_poll();
}

/* ---- power -------------------------------------------------------------------------- */

/* Wait for the power button, with the light blinking once every 2.4 seconds. */
static void wait_for_power(void)
{
    u32 low = 0, ms = 0;

    while (low < 30u) {
        wait_ms(1);
        if (++ms == 10000u)
            BKP_DR1 = 0; /* this start went well */
        low = power_button_level() < 30u ? low + 1u : 0;
        if (ms % 2400u < 5u)
            GPIO_BSRR(GPIOA) = POWER_LED;
        else
            GPIO_BRR(GPIOA) = POWER_LED;
    }
}

static void switch_on(void)
{
    GPIO_BSRR(GPIOA) = POWER_LED;
    motor_link_init();
    radio_link_init();
    display_start(crystal);
    wait_ms(5);
    GPIO_BSRR(GPIOA) = MOTOR_POWER;
    GPIO_BRR(GPIOB) = RADIO_RESET;
    GPIO_BSRR(GPIOA) = PA4_RAIL;
}

static void switch_off(void)
{
    usb_stop();
    rim_off();
    GPIO_BRR(GPIOA) = MOTOR_POWER;
    settings_flush();
    wait_ms(5);
    GPIO_BRR(GPIOA) = PA4_RAIL | POWER_LED;
    /* Wait for the button to be let go, or we would switch straight back on. */
    while (power_button_level() < 50u || pressed_now(POWER) || pressed_now(GUIDE))
        wait_ms(5);
    wait_ms(200);
    BKP_DR1 = 0;
    restart();
}

int main(void)
{
    u32 crashed, started = 0;

    watchdog_init();
    crashed = RCC_CSR >> 29 & 1u; /* the watchdog restarted us */
    RCC_CSR |= 1u << 24;          /* forget the reason */
    quiet();
    crystal = clock_init();
    pins_init();
    adc_init();
    PWR_CR |= 1u << 8; /* allow writing the backup register */

    if ((BKP_DR1 & 0xFFFFu) >= 3u || (pressed_now(VIEW) && pressed_now(MENU))) {
        switch_on(); /* the other chips must be awake to follow us into the loader */
        wait_ms(300);
        enter_loader();
    }
    BKP_DR1 = (BKP_DR1 & 0xFFFFu) + 1u;

    settings_load();
    if (!crashed)
        wait_for_power();
    switch_on();
    if (crystal)
        usb_start();

    SYST_RVR = (crystal ? 72000u : 64000u) - 1u;
    SYST_CVR = 0;
    SYST_CSR = 5u;

    for (;;) {
        if (crystal)
            usb_poll();
        motor_receive();
        radio_receive();
        motor_force();
        if (!(SYST_CSR & (1u << 16)))
            continue;
        /* once a millisecond */
        now_ms++;
        WATCHDOG_KICK();
        if (loader_wanted && let_go())
            enter_loader();
        own_buttons_poll();
        if (power_button_poll())
            switch_off();
        drop_stale();
        force_poll();
        settings_poll();
        motor_talk();
        rim_color();
        screen_poll();
        media_poll();
        report_poll();
        if (!started && now_ms >= 10000u) {
            started = 1;
            BKP_DR1 = 0;
        }
    }
}
