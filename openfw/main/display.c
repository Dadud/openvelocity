/*
 * The display: a DWIN DGUS II panel on USART2 with its own memory of screens and pictures.
 * We only write numbers into its variables and choose the screen. Written from scratch from
 * DWIN's public guide; addresses and screens are in docs/display/vp-map.md.
 *
 * Messages are 5A A5, length, 82 (write) or 83 (read), address, data. High bytes first.
 */
#include "display.h"
#include "start.h"

#define ASK_MS 500u
#define SILENT_MS 3000u
#define LIGHTS 10u             /* the row along the top of the dash, from variable 0x1035 on */
#define GAP_MS 5u              /* between messages, so the panel keeps up */

static const u16 address[CELLS] = {
    0x1004, 0x1305, 0x1306, 0x1307, 0x1308, 0x1309, 0x130A,
    0x130B, 0x130C, 0x130D, 0x130E, 0x130F, 0x1310, 0x1301,
    0x1355, 0x1467, 0x1468, 0x1469, 0x146A, 0x1386,
    0x1335, 0x1336,
    0x1311, 0x1312, 0x1313, 0x1314, 0x1315,
};
static u16 wanted[CELLS], shown[CELLS];
static u8 known[CELLS];        /* `shown` is what the panel really has */
static u8 page = DASH_PAGE, page_shown, light, light_shown;
static u8 rx[256], tx[6u + 2u * LIGHTS], rx_start, ready, turns;
static u8 lights, lights_shown, lights_last;
static u32 ask_in, silent, gap, next_live;

void display_start(int crystal)
{
    RCC_APB1ENR |= 1u << 17;
    GPIO_BSRR(GPIOA) = 1u << 3;
    GPIO_CRL(GPIOA) = (GPIO_CRL(GPIOA) & ~0xFF00u) | 0x8B00u; /* PA2 out, PA3 in */
    USART_CR1(USART2) = 0;
    USART_BRR(USART2) = crystal ? 78u : 69u; /* 460800 baud from half the clock */
    USART_CR3(USART2) = 0xC0u;
    DMA_CCR(6) = 0;
    DMA_CPAR(6) = USART2 + 4u;
    DMA_CMAR(6) = (u32)rx;
    DMA_CNDTR(6) = sizeof rx;
    DMA_CCR(6) = 0xA1u;
    DMA_CCR(7) = 0;
    DMA_CPAR(7) = USART2 + 4u;
    DMA_CMAR(7) = (u32)tx;
    DMA_CNDTR(7) = 0;
    USART_CR1(USART2) = 0x200Cu;
}

int display_ready(void) { return ready; }
void display_set(u32 cell, u32 value) { wanted[cell] = (u16)value; }
void display_page(u32 number) { page = (u8)number; }
void display_brightness(u32 percent) { light = (u8)percent; }
void display_lights(u32 count) { lights = (u8)(count < LIGHTS ? count : LIGHTS); }

/* `count` bytes after the length byte are already in tx. */
static void send(u32 count)
{
    tx[0] = 0x5A;
    tx[1] = 0xA5;
    tx[2] = (u8)count;
    DMA_CCR(7) = 0;
    DMA_CNDTR(7) = count + 3u;
    DMA_CCR(7) = 0x91u;
    gap = GAP_MS;
}

static void address_is(u32 command, u32 where)
{
    tx[3] = (u8)command;
    tx[4] = (u8)(where >> 8);
    tx[5] = (u8)where;
}

static void send_cell(u32 cell)
{
    address_is(0x82, address[cell]);
    tx[6] = (u8)(wanted[cell] >> 8);
    tx[7] = (u8)wanted[cell];
    shown[cell] = wanted[cell];
    known[cell] = 1;
    send(5);
}

/* The panel's setup word came back. Its lowest two bits are how the picture is turned. */
static void answered(u32 setup)
{
    u32 i;

    silent = 0;
    if ((setup & 3u) != 1u && turns < 5u) {
        turns++;
        address_is(0x82, 0x0080);
        tx[6] = 0x5A;
        tx[7] = 0;
        tx[8] = 0;
        tx[9] = 0x29;
        send(7);
        return;
    }
    if (ready)
        return;
    ready = 1;
    page_shown = 0xFF;
    light_shown = 0;
    lights_shown = 0xFF;
    for (i = 0; i < CELLS; i++)
        known[i] = 0;
}

static void receive(void)
{
    static const u8 start[8] = {0x5A, 0xA5, 8, 0x83, 0, 0x80, 2};
    u8 head = (u8)(256u - DMA_CNDTR(6)), have, i;

    while ((have = (u8)(head - rx_start))) {
        for (i = 0; i < 7u && i < have && rx[(u8)(rx_start + i)] == start[i]; i++)
            ;
        if (i == have || (i == 7u && have < 11u))
            return; /* could still become an answer */
        if (i < 7u) {
            rx_start++;
            continue;
        }
        i = rx[(u8)(rx_start + 10u)];
        rx_start = (u8)(rx_start + 11u);
        answered(i);
    }
}

void display_poll(void)
{
    u32 i;

    if (silent < SILENT_MS)
        silent++;
    else
        ready = turns = 0;
    if (ask_in)
        ask_in--;
    if (gap) {
        gap--;
        return;
    }
    if (DMA_CNDTR(7))
        return;
    receive();
    if (gap)
        return;
    if (!ask_in) {
        ask_in = ASK_MS;
        address_is(0x83, 0x0080);
        tx[6] = 2;
        send(4);
        return;
    }
    if (!ready)
        return;
    /* Fill in a screen before showing it. */
    for (i = 0; i < FIRST_LIVE; i++)
        if (!known[i] || shown[i] != wanted[i]) {
            send_cell(i);
            return;
        }
    if (page_shown != page) {
        address_is(0x82, 0x0084);
        tx[6] = 0x5A;
        tx[7] = 1;
        tx[8] = 0;
        tx[9] = page_shown = page;
        send(7);
        return;
    }
    if (light_shown != light) {
        address_is(0x82, 0x0082);
        tx[6] = light_shown = light;
        send(4);
        return;
    }
    if (page != DASH_PAGE)
        return;
    /* Takes turns with the controls below, so neither holds up the other. */
    lights_last = !lights_last && lights_shown != lights;
    if (lights_last) {
        address_is(0x82, 0x1035);
        for (i = 0; i < LIGHTS; i++) { /* the pictures 25 off, 26 red, 27 green, 28 blue */
            tx[6u + 2u * i] = 0;
            tx[7u + 2u * i] = i >= lights ? 25 : i < 6u ? 27 : i < 9u ? 28 : 26;
        }
        lights_shown = lights;
        send(3u + 2u * LIGHTS);
        return;
    }
    for (i = FIRST_LIVE; i < CELLS; i++) {
        next_live = next_live + 1u < CELLS && next_live >= FIRST_LIVE ? next_live + 1u : FIRST_LIVE;
        if (!known[next_live] || shown[next_live] != wanted[next_live]) {
            send_cell(next_live);
            return;
        }
    }
}
