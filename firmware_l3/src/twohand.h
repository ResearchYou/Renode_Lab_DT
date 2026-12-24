/* PressGuard two-hand control type IIIC (spec section 3 and 6, TODO 4).
 *
 * Both buttons must be pressed at most 500 ms apart (exactly 500 ms starts); releasing either one
 * stops the stroke before the mute zone (the controller checks `pg_twohand_held`). No restart
 * until both buttons are released (anti-tie-down): a button held across a stop must be let go
 * before it counts again.
 */
#ifndef PG_TWOHAND_H
#define PG_TWOHAND_H

#include <stdbool.h>
#include <stdint.h>

#include "pressguard.h"

struct pg_twohand {
    bool left;           /* left button pressed now (NO closed, NC open) */
    bool right;          /* right button pressed now */
    bool left_latched;   /* left press is part of the current cycle */
    bool right_latched;
    bool started;        /* a valid two-hand start happened; held until either is released */
    bool activated;      /* one button went down and the 500 ms window is running */
    uint32_t first_ms;   /* when the first of the two went down */
    bool need_release;   /* a stroke ended (or was aborted): both must be released to rearm */
};

void pg_twohand_init(struct pg_twohand *th);

/* Feed the button states at now_ms. Returns true on the edge where both are held together
 * within the 500 ms window and both were released since the last start. */
bool pg_twohand_update(struct pg_twohand *th, bool left_pressed, bool right_pressed,
                       uint32_t now_ms);

/* True while both buttons are held and part of a valid start (stroke may keep moving). */
bool pg_twohand_held(const struct pg_twohand *th);

/* Call when the stroke ends or is aborted: the next start needs both released. */
void pg_twohand_stop(struct pg_twohand *th);

/* True when both buttons are released (anti-tie-down rearm condition). */
bool pg_twohand_released(const struct pg_twohand *th);

#endif