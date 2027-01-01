/* The radio inside WCH's CH58x (wheel base) and CH32V208 (rim). Which one is chosen by the build. */
#ifndef OV_AIR_H
#define OV_AIR_H

#include "types.h"

#define PACKET 64u /* the longest packet we keep */
#define AIR_ROOM 68u /* words the radio may fill: type, length, data, and a few bytes of its own */

#define HEARD 1u /* what air_news() can say */
#define SENT 2u

/* Radio tuned and set to this rim's channel and address. Both buffers stay in use: type, length, data. */
void air_start(u32 rim, u32 *heard, const u32 *to_send);
/* Afterwards it turns round by itself: a heard packet is answered, and a sent one is followed by listening. */
void air_listen(void);
void air_send(void);
/* In the radio's interrupt: what happened since the last time. */
u32 air_news(void);
/* Length of the packet in the buffer, or 0 if it can't be right. */
u32 air_length(const u32 *heard);

#endif
