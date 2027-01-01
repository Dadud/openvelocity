#ifndef OV_LINK_H
#define OV_LINK_H

#include "ch58x.h"

#define ANSWER 20u /* bytes the rim gets back for each of its packets */
#define PACKET 64u /* the longest packet we keep */

/* Radio on, listening to this rim. */
void link_start(u32 rim);
/* A packet from the rim since the last call: copies it and returns its length, else 0. */
u32 link_received(u8 *packet);
/* What the rim gets back from now on. */
void link_answer(const u8 *data, u32 length);
/* Call at least once a millisecond: listens again after an answer, or when nothing came of it. */
void link_poll(u32 ticks);
void link_interrupt(void) INTERRUPT;

#endif
