/* The rim's side of the link: it speaks every 5 ms and listens for the base's answer. */
#include "air.h"
#include "rim.h"

static u32 heard_buffer[AIR_ROOM];
static u32 send_buffer[8]; /* type, length, up to 30 bytes */
static u8 kept[PACKET];
static volatile u8 kept_length, waiting;
static u32 silence;

void link_start(u32 rim)
{
    air_start(rim, heard_buffer, send_buffer);
    ENABLE(IRQ_RADIO) = 1u << (IRQ_RADIO & 31u);
}

void link_interrupt(void)
{
    u32 i, length;

    if (!(air_news() & HEARD) || !waiting)
        return;
    length = air_length(heard_buffer);
    if (!length)
        return;
    for (i = 0; i < length; i++)
        kept[i] = ((const u8 *)heard_buffer)[2 + i];
    kept_length = (u8)length;
    waiting = 0;
}

void link_send(const u8 *message, u32 length)
{
    u8 *to = (u8 *)send_buffer;
    u32 i;

    if (!waiting)
        silence = 0;
    else if (silence < 0xFFFFu)
        silence++;
    waiting = 0;
    for (i = 0; i < length; i++)
        to[2 + i] = message[i];
    to[0] = 0xFFu;
    to[1] = (u8)length;
    waiting = 1;
    air_send();
}

u32 link_answer(u8 *packet)
{
    u32 was = pause_interrupts(), i, length = kept_length;

    for (i = 0; i < length; i++)
        packet[i] = kept[i];
    kept_length = 0;
    resume_interrupts(was);
    return length;
}

u32 link_silence(void)
{
    return silence;
}
