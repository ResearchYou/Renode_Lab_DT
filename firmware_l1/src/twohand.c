/* TODO 4 (twohand.c): Two-hand control type IIIC.
 * Require both buttons to be pressed within the two-hand window before a start. Releasing
 * either button stops the stroke, and anti-tie-down keeps a start from repeating until both
 * buttons have been released.
 */
#include "twohand.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

void pg_twohand_init(struct pg_twohand *th)
{
    memset(th, 0, sizeof(*th));
}

bool pg_twohand_update(struct pg_twohand *th, bool left_pressed, bool right_pressed,
                       uint32_t now_ms)
{
    (void)th;
    (void)left_pressed;
    (void)right_pressed;
    (void)now_ms;
    return false;
}

bool pg_twohand_held(const struct pg_twohand *th)
{
    (void)th;
    return false;
}

void pg_twohand_stop(struct pg_twohand *th)
{
    (void)th;
}

bool pg_twohand_released(const struct pg_twohand *th)
{
    (void)th;
    return false;
}
