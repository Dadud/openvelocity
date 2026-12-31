/*
 * OpenVelocity patch payload: SELECT hands the D-pad to the wheel's own screen.
 *
 * Original code, no vendor bytes. Runs on the main chip (base part 4, stock 1.92) in
 * place of the stock SELECT check, once per rim frame, in the main loop (not an interrupt).
 *
 *   Main dash, SELECT pressed ......... turn the latch on, or off again
 *   Any other page, SELECT pressed .... stock behavior (confirm)
 *   Latch on .......................... D-pad up/down moves through the
 *                                       menu (down opens it), right confirms,
 *                                       left goes back, and the game sees the D-pad as released
 *
 * With the latch off, the frame is not touched and SELECT does what it did before.
 */
typedef unsigned char u8;
typedef unsigned int u32;

#define REG8(a) (*(volatile u8 *)(a))

#define RIM_BUTTONS REG8(0x2000A2B0u) /* bit 7 SELECT, bit 6 BACK */
#define RIM_DPAD REG8(0x2000A2B2u)    /* bit 4 up, 5 right, 6 down, 7 left */
#define SELECT_HELD REG8(0x20000773u) /* stock "already handled" flag */
#define MENU_LOCKED REG8(0x200001E8u)
#define PAGE REG8(0x20002C17u)
#define PAGE_DASH 7u

/* Above the stock initial stack pointer (0x2000f720), so stock code never uses it. */
#define STATE (*(volatile u32 *)0x2000FFF0u)
#define MAGIC 0x4F560000u /* RAM is random at power-on */
#define LATCHED 0x100u

/* Stock functions; the linker flags give their addresses. */
extern void stock_select(void);
extern void stock_back(void);
extern void stock_previous(u32 steps);
extern void stock_next(u32 steps); /* on the main dash this opens the menu */

void ov_select(void)
{
    u32 state = STATE;
    u32 dpad, pressed;

    if ((state & 0xFFFF0000u) != MAGIC)
        state = MAGIC;

    if (!(RIM_BUTTONS & 0x80u)) {
        SELECT_HELD = 0;
    } else if (!SELECT_HELD && !MENU_LOCKED) {
        SELECT_HELD = 1;
        if (PAGE == PAGE_DASH)
            state ^= LATCHED;
        else
            stock_select();
    }

    dpad = RIM_DPAD & 0xF0u;
    pressed = dpad & ~state;
    state = (state & ~0xF0u) | dpad;
    STATE = state;

    if (!(state & LATCHED) || MENU_LOCKED)
        return;

    RIM_DPAD &= 0x0Fu;
    if (pressed & 0x10u)
        stock_previous(1);
    else if (pressed & 0x40u)
        stock_next(1);
    else if (pressed & 0x20u)
        stock_select();
    else if (pressed & 0x80u)
        stock_back();
}
