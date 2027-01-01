/*
 * The fast loop: 18,000 times a second the converters measure two winding currents and the supply, in the middle of a
 * PWM round. This turns them into the rotor's frame, compares them with what is wanted, and sets the next voltages.
 *
 * The steps are the textbook ones for such a motor. Gains, limits and rates are stock's (EV-371).
 * Everything that can stop the motor is decided here, so that it doesn't wait for the main loop.
 */
#include "motor.h"

#define D_P (4.0f * 5000.0f / UNIT)
#define D_I (4000.0f * 5000.0f / 8192.0f / UNIT)
#define Q_P (4.0f * 2000.0f / UNIT)
#define Q_I (2000.0f * 2000.0f / 8192.0f / UNIT)
#define D_MOST 27500.0f
#define V_MOST_SQUARED (28000.0f * 28000.0f)
#define SMOOTH 0.2f
#define STEP 1500.0f           /* the most the wanted current changes in a round */
#define TURN_IN 4000.0f        /* 5 A along the first winding, to find where the magnets point */

#define MOST_CURRENT (36.0f / 41.2f * UNIT)
#define CURRENT_ROUNDS 180u    /* 10 ms. Stock waits about 1.7 s */
#define VOLT (4096.0f / 69.0f) /* in counts of the converter */
#define LOWEST (12.0f * VOLT)
#define HIGHEST (45.0f * VOLT)
#define CALM (40.0f * VOLT)
#define SUPPLY_ROUNDS 200u     /* 11 ms. Stock needs 100 of its readings, about 20 ms */
#define PAUSE 1800u            /* rounds the motor stays off after too high a voltage */
#define PAUSES 10u             /* in quick succession, and it stays off for good */
#define FORGIVE 18000u         /* one is forgotten for each calm second: violent hands can cause them too */
#define PRESENT (15.0f * VOLT)
#define PRESENT_ROUNDS 1800u   /* 0.1 s */
#define LEARN_ROUNDS 8192u
#define OFFSET_RANGE 300.0f    /* how far the currents' zero may be from the middle */
#define JUMP 200               /* counts between two readings: 140 rad/s */

__attribute__((section(".bss.look"))) volatile struct look look;
volatile u32 rounds, sensor, sensor_seen;
volatile s32 travelled, start_angle;
volatile float push;
u32 pole_pairs = 5;

static float offset_b, offset_c, rest_volts;
static float d, q, d_sum, q_sum, target;
static u32 learned, over, low, high, paused, pauses, calm, present;
static u32 reading, step, jumps;

static float absolute(float x) { return x < 0 ? -x : x; }
static float within(float x, float most) { return x > most ? most : x < -most ? -most : x; }
static float root(float x) { float y; __asm("vsqrt.f32 %0, %1" : "=t"(y) : "t"(x)); return y; }

/* x in turns. Good to 4 parts in a million. */
static float sine(float x)
{
    float y;

    x -= (float)(s32)x;                     /* -1 to 1 */
    if (x > 0.5f)
        x -= 1.0f;
    else if (x < -0.5f)
        x += 1.0f;
    if (x > 0.25f)
        x = 0.5f - x;
    else if (x < -0.25f)
        x = -0.5f - x;
    x *= 6.2831853f;
    y = x * x;
    return x * (1.0f + y * (-1.6666667e-1f + y * (8.3333310e-3f + y * (-1.9840874e-4f + y * 2.7525562e-6f))));
}

static void stage_off(void)
{
    TIM_CCER(TIM1) = 0x1000u; /* only the channel that times the converters */
    d = q = d_sum = q_sum = target = 0;
}

static void fail(u32 why)
{
    faults |= why;
    stage_off();
}

/* One byte a round, as stock: the sensor puts out 14 bits of angle first. */
static void sensor_step(void)
{
    s32 moved;

    if (step && !(SPI_SR & 1u)) {
        jumps++;                            /* the byte should have been here long ago */
        GPIO_BSRR(GPIOE) = 1u << 10;
        step = 0;
    } else if (step) {
        reading = reading << 8 | (SPI_DR & 0xFFu);
    }
    if (step < 3u) {
        if (!step) {
            GPIO_BRR(GPIOE) = 1u << 10;
            reading = 0;
        }
        SPI_DR = step ? 0x03u : 0xA0u;
        step++;
    } else {
        GPIO_BSRR(GPIOE) = 1u << 10;
        step = 0;
        reading = reading >> 10 & 0x3FFFu;
        moved = (s32)((reading - sensor + TURN / 2u) & (TURN - 1u)) - TURN / 2;
        if (!sensor_seen || (moved < JUMP && moved > -JUMP)) {
            travelled += sensor_seen ? moved : 0;
            sensor = reading;
            sensor_seen = 1;
            jumps = 0;
        } else
            jumps++;
    }
    if (jumps >= 3u)
        fail(SENSOR);
}

static void supply(float volts)
{
    u32 burn;
    float over_rest = volts - rest_volts - 24.0f * VOLT;

    low = volts < LOWEST ? low + 1u : 0;
    high = volts > HIGHEST ? high + 1u : 0;
    if (state > LEARNING) {
        if (low > SUPPLY_ROUNDS)
            fail(TOO_LOW);
        if (high > SUPPLY_ROUNDS && !paused) {
            stage_off();
            paused = PAUSE;
            if (++pauses >= PAUSES)
                fail(TOO_HIGH);
        }
        if (volts >= CALM)
            calm = 0;
        else if (paused)
            paused--;
        else if (pauses && ++calm >= FORGIVE) {
            calm = 0;
            pauses--;
        }
        burn = over_rest > 2.5f * VOLT ? 1800u : over_rest > 0 ? 900u : 0;
        TIM_CCR2(TIM4) = burn;
    }
}

static void stage(float v_alpha, float v_beta)
{
    float a = v_alpha, b = -0.5f * v_alpha + 0.8660254f * v_beta, c = -0.5f * v_alpha - 0.8660254f * v_beta;
    float top = a > b ? a : b, bottom = a < b ? a : b, middle, arr = (float)TIM_ARR(TIM1), each;

    top = top > c ? top : c;
    bottom = bottom < c ? bottom : c;
    middle = 0.5f * (top + bottom);
    each = arr / (1.7320508f * UNIT);
    TIM_CCR1(TIM1) = (u32)(0.5f * arr + (a - middle) * each);
    TIM_CCR2(TIM1) = (u32)(0.5f * arr + (b - middle) * each);
    TIM_CCR3(TIM1) = (u32)(0.5f * arr + (c - middle) * each);
    TIM_CCER(TIM1) = 0x1555u;
}

void current_interrupt(void)
{
    float raw_b = (float)ADC_JDR1(ADC_A), raw_c = (float)ADC_JDR1(ADC_B), volts = (float)ADC_JDR2(ADC_A);
    float b, c, alpha, beta, turns, sin, cos, p, v_d, v_q, most, size;

    ADC_SR(ADC_A) = ~0xCu;
    ADC_SR(ADC_B) = ~0xCu;
    rounds++;
    sensor_step();
    supply(volts);

    if (state == WAITING) {
        present = volts > PRESENT && sensor_seen ? present + 1u : 0;
        if (present > PRESENT_ROUNDS)
            state = LEARNING;
        return;
    }
    if (state == LEARNING) {
        offset_b += raw_b;
        offset_c += raw_c;
        rest_volts += volts;
        if (++learned < LEARN_ROUNDS)
            return;
        offset_b /= (float)LEARN_ROUNDS;
        offset_c /= (float)LEARN_ROUNDS;
        rest_volts /= (float)LEARN_ROUNDS;
        if (absolute(offset_b - 2048.0f) > OFFSET_RANGE || absolute(offset_c - 2048.0f) > OFFSET_RANGE)
            fail(CURRENT_SENSOR);
        state = IDLE;
        return;
    }

    b = (offset_b - raw_b) * 16.0f;
    c = (offset_c - raw_c) * 16.0f;
    alpha = -(b + c);
    beta = (b - c) * 0.57735027f;
    size = alpha * alpha + beta * beta;
    over = size > MOST_CURRENT * MOST_CURRENT ? over + 1u : 0;
    if (over > CURRENT_ROUNDS)
        fail(TOO_MUCH_CURRENT);
    if (TIM_CCER(TIM1) & 0x555u && !(TIM_BDTR(TIM1) & 0x8000u))
        fail(CUT_OFF);                      /* the chip's own comparators switched the stage off */
    if (state < TURNING_IN || faults || paused) {
        stage_off();
        return;
    }

    turns = state == TURNING_IN ? 0.0f : (float)((s32)sensor - start_angle) * (float)pole_pairs / (float)TURN;
    sin = sine(turns);
    cos = sine(turns + 0.25f);
    d += SMOOTH * (alpha * cos + beta * sin - d);
    q += SMOOTH * (beta * cos - alpha * sin - q);

    if (state == SEARCHING) {
        v_d = 0;
        v_q = push;
        target = d_sum = q_sum = 0;
    } else {
        target += within((state == TURNING_IN ? 0.0f : wanted) - target, STEP);
        p = ((state == TURNING_IN ? TURN_IN : 0.0f) - d);
        d_sum = within(d_sum + p * D_I, D_MOST);
        v_d = within(d_sum + p * D_P, D_MOST);
        most = root(V_MOST_SQUARED - v_d * v_d);
        p = target - q;
        q_sum = within(q_sum + p * Q_I, most);
        v_q = within(q_sum + p * Q_P, most);
    }
    stage(v_d * cos - v_q * sin, v_d * sin + v_q * cos);
}
