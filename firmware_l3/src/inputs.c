/* TODO 3 (inputs.c): Dual-channel inputs.
 * Handle the equivalent ESTOP and OSSD pairs and the antivalent two-hand pairs with
 * discrepancy timers, latched faults and reset recovery on the RESET falling edge. Any
 * channel open stops at once. The safe default keeps the stop asserted and all outputs false.
 */
#include "inputs.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

void pg_inputs_init(struct pg_inputs *in)
{
    memset(in, 0, sizeof(*in));
    in->stop_now = true;
}

void pg_inputs_update(struct pg_inputs *in, uint16_t raw, uint32_t now_ms)
{
    (void)raw;
    (void)now_ms;
    in->stop_now = true;
}

bool pg_inputs_reset_edge(struct pg_inputs *in, bool reset_now, bool reset_prev)
{
    (void)in;
    (void)reset_now;
    (void)reset_prev;
    return false;
}

bool pg_inputs_clear(const struct pg_inputs *in)
{
    (void)in;
    return false;
}

bool pg_inputs_stop_now(const struct pg_inputs *in)
{
    return in->stop_now;
}

bool pg_inputs_faulted(const struct pg_inputs *in)
{
    (void)in;
    return false;
}

bool pg_inputs_waiting_reset(const struct pg_inputs *in)
{
    (void)in;
    return false;
}
