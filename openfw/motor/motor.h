/* What the three parts of our motor program share. SIMULATION ONLY, see main.c. */
#ifndef OV_MOTOR_H
#define OV_MOTOR_H

#include "stm32f1.h"

#define EARLY __attribute__((section(".early"), noinline))

/* ---- registers this chip has and an STM32F103 doesn't ---- */
#define GPIOD 0x40011400u
#define GPIOE 0x40011800u
#define TIM4 0x40000800u
#define TIM_CCR1(t) REG32((t) + 0x34u)
#define TIM_CCR2(t) REG32((t) + 0x38u)
#define TIM_CCR3(t) REG32((t) + 0x3Cu)
#define TIM_BDTR(t) REG32((t) + 0x44u)
#define SPI_CR1 REG32(0x40003800u)
#define SPI_CR2 REG32(0x40003804u)
#define SPI_SR REG32(0x40003808u)
#define SPI_DR REG32(0x4000380Cu)
#define SPI_CRC REG32(0x40003810u)
#define SPI_I2S REG32(0x4000381Cu)
#define ADC_A 0x40020800u
#define ADC_B 0x40020C00u
#define ADC_D 0x40021C00u
#define ADC_SR(a) REG32((a) + 0x00u)
#define ADC_CR1(a) REG32((a) + 0x04u)
#define ADC_CR2(a) REG32((a) + 0x08u)
#define ADC_SMPR2(a) REG32((a) + 0x10u)
#define ADC_SQR1(a) REG32((a) + 0x2Cu)
#define ADC_SQR3(a) REG32((a) + 0x34u)
#define ADC_JSQR(a) REG32((a) + 0x38u)
#define ADC_JDR1(a) REG32((a) + 0x3Cu)
#define ADC_JDR2(a) REG32((a) + 0x40u)

/* ---- units: 32768 is the current converters' end, 41.2 A (A-53), and all the voltage there is ---- */
#define UNIT 32768.0f
#define FULL 7600.0f           /* the most force, stock's own limit: 9.6 A (EV-241) */
#define TURN 16384             /* counts of the position sensor in a turn */
#define ROUNDS_PER_MS 18u      /* rounds of the PWM timer */

enum mode { WAITING, LEARNING, IDLE, TURNING_IN, SEARCHING, RUNNING };
enum fault { FINE, TOO_LOW = 1, TOO_HIGH = 2, TOO_MUCH_CURRENT = 4, SENSOR = 8, CURRENT_SENSOR = 16, CUT_OFF = 32 };

/* At the start of RAM, so that the simulation can look at it. */
extern volatile struct look {
    float wanted;                    /* current that makes torque */
    u32 faults;                      /* what stopped the motor. Stays until the power goes */
    enum mode state;
} look;
#define wanted look.wanted
#define faults look.faults
#define state look.state

/* current.c: the fast loop, in the interrupt of the current converters */
extern volatile u32 rounds;          /* of the PWM timer since the start: our clock */
extern volatile s32 travelled;       /* counts since the start, over any number of turns */
extern volatile u32 sensor;          /* the last angle, 0 to 16383 */
extern volatile u32 sensor_seen;     /* there has been one */
extern volatile float push;          /* fixed voltage while it searches for the center */
extern volatile s32 start_angle;     /* where the sensor is when the magnets point at the first winding */
extern u32 pole_pairs;
void current_interrupt(void);

/* force.c: what the force should be, once a millisecond */
void force_message(const u8 *body);
void force_settings(const u8 *message);
void force_forget(void);
float force_step(s32 position, float speed, u32 heard, u32 heat);
void force_ready(void);

#endif
