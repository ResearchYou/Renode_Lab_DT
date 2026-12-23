/* TODO 5 (stroke.c): Stroke state machine.
 * Own the channel state, the valve decision and the fault latches for the closing, muted,
 * dwell and return cycle. A curtain break stops during closing, muting needs the mute zone
 * with consistent position switches, an abort returns to TDC on the next start, and an
 * emergency stop is stop category 0 with reset on the falling edge.
 */
#include "stroke.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

void pg_stroke_init(struct pg_stroke *st)
{
    memset(st, 0, sizeof(*st));
    st->state = PG_ST_BOOT;
}

void pg_stroke_step(struct pg_stroke *st, const struct pg_stroke_in *in, uint32_t now_ms,
                    struct pg_stroke_out *out)
{
    (void)st;
    (void)in;
    (void)now_ms;
    memset(out, 0, sizeof(*out));
    out->state = PG_ST_BOOT;
}