#ifndef OV_START_H
#define OV_START_H

#include "stm32f1.h"

/* Placed right behind the vectors, so it still works when later blocks are damaged. */
#define EARLY __attribute__((section(".early"), noinline))

#define WATCHDOG_KICK() (IWDG_KR = 0xAAAAu)

void watchdog_init(void);
/* Switch off whatever the loader left running, so no stray interrupt can reach us. */
void quiet(void);
/* 72 MHz from the crystal. Returns 0 if the crystal is dead and the clock is 64 MHz instead. */
int clock_init(void);
/* Restart into the loader, which starts the installed program again. */
void restart(void) __attribute__((noreturn));
int main(void);
/* A program may supply this. It runs first, before any variable has its value. */
void check_program(void);

#endif
