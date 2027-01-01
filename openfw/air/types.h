#ifndef OV_TYPES_H
#define OV_TYPES_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed short s16;
typedef signed int s32;

#define R8(a) (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))

#define INTERRUPT __attribute__((interrupt))

static inline u32 pause_interrupts(void)
{
    u32 was;
    __asm__ volatile("csrrci %0, mstatus, 8" : "=r"(was));
    return was & 8u;
}

static inline void resume_interrupts(u32 was)
{
    __asm__ volatile("csrs mstatus, %0" : : "r"(was));
}

#endif
