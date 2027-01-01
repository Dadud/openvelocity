/* The base's side of the link: the rim speaks every 5 ms, and the radio answers each of its packets by itself. */
#include "link.h"

static u32 heard_buffer[AIR_ROOM];
static u32 answer_buffer[8]; /* type, length, 20 bytes */
static u8 kept[PACKET];
static volatile u8 kept_length, turn;
static u32 since;

static void listen(void)
{
    turn = 0;
    air_listen();
}

void link_start(u32 rim)
{
    answer_buffer[0] = ANSWER << 8 | 0xFFu;
    air_start(rim, heard_buffer, answer_buffer);
    ENABLE(IRQ_RADIO) = 1u << IRQ_RADIO;
    listen();
}

void link_interrupt(void)
{
    u32 what = air_news(), i, length;
    const u8 *heard = (const u8 *)heard_buffer;

    if (what & HEARD && !turn) {
        length = air_length(heard_buffer);
        for (i = 0; i < length; i++)
            kept[i] = heard[2 + i];
        if (length)
            kept_length = (u8)length;
        turn = 1; /* the answer is on its way out */
    }
    if (what & SENT)
        turn = 2;
}

u32 link_received(u8 *packet)
{
    u32 was = pause_interrupts(), i, length = kept_length;

    for (i = 0; i < length; i++)
        packet[i] = kept[i];
    kept_length = 0;
    resume_interrupts(was);
    return length;
}

void link_answer(const u8 *data, u32 length)
{
    u8 *to = (u8 *)answer_buffer + 2;
    u32 i;

    for (i = 0; i < ANSWER && i < length; i++)
        to[i] = data[i];
}

void link_poll(u32 ticks)
{
    static u8 before;

    if (turn != before) {
        before = turn;
        since = ticks;
    }
    /* At once after the answer. And should the end of an answer never be reported, 2 to 3 ticks after the packet. */
    if (turn == 2 || (turn == 1 && ticks - since > 2u)) {
        listen();
        before = 0;
    }
}
