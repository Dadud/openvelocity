/* A test program for the virtual chip's interrupts. It never goes on a wheel. */
#include <stdint.h>
#define R(a) (*(volatile uint32_t *)(a))
enum { TIM2 = 0x40000000, U2 = 0x40004400, DMA = 0x40020000, NVIC = 0xE000E100, SCB = 0xE000ED00, TICK = 0xE000E010 };

struct {
    uint32_t done, ticks, timer, nested, masked, order[4], orders, sent, half, whole, idle, left, kept, psp, svc, float_ok;
} volatile seen __attribute__((section(".seen")));
static volatile uint32_t in_tick;
static uint8_t box[8] __attribute__((aligned(4)));

static void note(uint32_t who) { if (seen.orders < 4) seen.order[seen.orders++] = who; }
static void tick(void)
{
    seen.ticks++;
    in_tick = 1;
    if (seen.ticks == 3) for (volatile int i = 0; i < 900; i++) { }   /* long enough for the timer to break in */
    in_tick = 0;
}
static void timer(void) { R(TIM2 + 0x10) = 0; seen.timer++; if (in_tick) seen.nested++; }
static void low(void) { note(1); }
static void high(void) { note(2); }
static void svc(void) { seen.svc++; }
static void usart(void)
{
    uint32_t sr = R(U2);
    if (sr & 16) { (void)R(U2 + 4); seen.idle++; seen.left = R(DMA + 0x70); }
    if (sr & 128 && R(U2 + 0xC) & 128) {
        if (seen.sent < 5) R(U2 + 4) = 'a' + seen.sent++;
        else R(U2 + 0xC) &= ~128u;
    }
}
static void dma(void)
{
    uint32_t f = R(DMA);
    if (f & 4u << 20) seen.half++;
    if (f & 2u << 20) seen.whole++;
    R(DMA + 4) = f;
}
static void start(void)
{
    for (volatile uint32_t *p = (uint32_t *)0x20000000; p < (uint32_t *)0x20001000; p++) *p = 0;
    R(SCB + 8) = 0x08010000;                            /* our own table */
    R(0x40021018) = 0x0D;
    R(0x4002101C) = 1u << 17 | 1;
    R(0x40021014) = 0x15;
    R(0x40010800) = 0x44444B44;                         /* A2 sends */

    /* two requests made while masked are taken by priority once allowed */
    __asm volatile("cpsid i");
    R(NVIC + 0x300) = 0x10u << 0 | 0x80u << 8;          /* interrupt 0 above 1 */
    R(NVIC) = 3;
    R(NVIC + 0x100) = 2; R(NVIC + 0x100) = 1;
    seen.masked = seen.orders;
    __asm volatile("cpsie i");
    __asm volatile("nop");

    /* registers survive an interrupt, on the second stack too */
    static uint32_t own[64];
    uint32_t kept;
    __asm volatile("msr psp, %1\n movs r0, #2\n msr control, r0\n isb\n"
                   "ldr r1, =0x12345678\n mov r12, r1\n cmp r1, r1\n svc #0\n"
                   "ite eq\n moveq %0, r12\n movne %0, #0\n mrs r2, psp\n subs r2, r2, %1\n"
                   "movs r0, #0\n msr control, r0\n isb\n ldr r3, =seen\n str r2, [r3, %2]\n"
                   : "=&r"(kept) : "r"(own + 64), "I"(__builtin_offsetof(__typeof__(seen), psp)) : "r0", "r1", "r2", "r3", "r12", "cc", "memory");
    seen.kept = kept;

    R(0xE000ED20) = 0xF0000000;                         /* tick lowest */
    R(NVIC + 0x31C) = 0x20;                             /* timer 2 high */
    R(TIM2 + 0x28) = 7; R(TIM2 + 0x2C) = 99; R(TIM2 + 0xC) = 1;     /* every 100 us at 8 MHz */
    R(TIM2) = 1;
    R(TICK + 4) = 7999; R(TICK + 8) = 0; R(TICK) = 7;   /* every 1 ms */

    R(DMA + 0x70) = 4;                                  /* channel 6: eight bytes in, circular */
    R(DMA + 0x74) = U2 + 4; R(DMA + 0x78) = (uint32_t)box; R(DMA + 0x70) = 8; R(DMA + 0x6C) = 0xA7;
    R(U2 + 8) = 8000000 / 115200; R(U2 + 0x14) = 0x40;
    R(U2 + 0xC) = 0x2000 | 0x80 | 0x10 | 0xC;
    R(NVIC) = 1u << 28 | 1u << 16;
    R(NVIC + 4) = 1u << 6;
    while (seen.ticks < 10) __asm volatile("wfi");
    R(TIM2) = 0; R(TICK) = 0;
    seen.done = 1;
    for (;;) __asm volatile("wfi");
}

__attribute__((section(".vectors"), used)) void *const vectors[] = {
    (void *)0x20004000, start, [11] = svc, [15] = tick, [16] = high, [17] = low,
    [32] = dma, [44] = timer, [54] = usart,
};
