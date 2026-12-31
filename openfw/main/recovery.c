/*
 * The way back when an update went wrong. Written from scratch.
 *
 * Before anything else runs, the program checks itself against the number build.py adds behind
 * it. If a block is missing or damaged, it asks the loader to stay, so stock or a good copy can
 * be sent again. All of this sits right behind the vectors and calls nothing outside it: only
 * damage in these first blocks can stop it.
 */
#include "recovery.h"
#include "start.h"

#define PROGRAM 0x08010000u
#define SAVED_PAGE 0x08039000u     /* first byte tells the loader what to do */
#define PAGE_SIZE 0x800u
#define STAY_IN_LOADER 1u

extern u32 _data_load, _data_start, _data_end;

EARLY static void flash_wait(void)
{
    while (FLASH_SR & 1u)
        ;
}

/* Tell the loader to stay, by changing one byte of the saved settings and nothing else. */
EARLY void save_loader_request(void)
{
    static u16 page[PAGE_SIZE / 2u];
    const volatile u16 *saved = (const volatile u16 *)SAVED_PAGE;
    u32 i, attempt;

    RCC_CR |= 1u; /* writing flash needs the internal clock */
    for (i = 0; i < PAGE_SIZE / 2u; i++)
        page[i] = saved[i];
    page[0] = (u16)((page[0] & 0xFF00u) | STAY_IN_LOADER);
    for (attempt = 0; attempt < 3u; attempt++) {
        for (i = 0; i < PAGE_SIZE / 2u && saved[i] == page[i]; i++)
            ;
        if (i == PAGE_SIZE / 2u)
            return;
        WATCHDOG_KICK();
        FLASH_KEYR = 0x45670123u;
        FLASH_KEYR = 0xCDEF89ABu;
        flash_wait();
        FLASH_CR = 2u; /* erase one page */
        FLASH_AR = SAVED_PAGE;
        FLASH_CR = 0x42u;
        flash_wait();
        FLASH_CR = 1u; /* program */
        for (i = 0; i < PAGE_SIZE / 2u; i++) {
            *(volatile u16 *)(SAVED_PAGE + 2u * i) = page[i];
            flash_wait();
        }
        FLASH_CR = 0x80u; /* lock */
    }
}

EARLY void check_program(void)
{
    const volatile u32 *at = (const volatile u32 *)PROGRAM;
    const volatile u32 *end = &_data_load + (&_data_end - &_data_start);
    u32 sum = 0x811C9DC5u;

    while (at < end)
        sum = (sum ^ *at++) * 0x01000193u;
    if (sum == *end)
        return;
    save_loader_request();
    restart();
}
