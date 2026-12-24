#include "inputs.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

static bool bit(uint16_t raw, uint16_t mask)
{
    return (raw & mask) != 0u;
}

static bool is_equivalent(unsigned pair)
{
    return pair == PG_PAIR_ESTOP || pair == PG_PAIR_OSSD;
}

static bool pair_a(uint16_t raw, unsigned pair)
{
    switch (pair) {
    case PG_PAIR_ESTOP:
        return bit(raw, PG_IN_ESTOP_1);
    case PG_PAIR_OSSD:
        return bit(raw, PG_IN_OSSD_1);
    case PG_PAIR_TH_L:
        return bit(raw, PG_IN_TH_L_NO);
    default:
        return bit(raw, PG_IN_TH_R_NO);
    }
}

static bool pair_b(uint16_t raw, unsigned pair)
{
    switch (pair) {
    case PG_PAIR_ESTOP:
        return bit(raw, PG_IN_ESTOP_2);
    case PG_PAIR_OSSD:
        return bit(raw, PG_IN_OSSD_2);
    case PG_PAIR_TH_L:
        return bit(raw, PG_IN_TH_L_NC);
    default:
        return bit(raw, PG_IN_TH_R_NC);
    }
}

/* Equivalent: must be equal (a mismatch is a disagreement). Antivalent: the pressed state is
 * NO closed with NC open; the plant's operator leaves NC open (0) while the hand is up and
 * only closes it for the 3 ms NO/NC transition, so a released pair may read NO open with
 * either NC value. A disagreement is both contacts closed together (NC stuck while NO
 * closes, spec section 5 E2). */
static bool disagrees(uint16_t raw, unsigned pair)
{
    bool a = pair_a(raw, pair);
    bool b = pair_b(raw, pair);

    return is_equivalent(pair) ? a != b : (a && b);
}

/* "Closed"/healthy: equivalent pair both 1; antivalent NO 1 and NC 0. */
static bool pair_closed(uint16_t raw, unsigned pair)
{
    bool a = pair_a(raw, pair);
    bool b = pair_b(raw, pair);

    return is_equivalent(pair) ? (a && b) : (a && !b);
}

/* "Open"/released: equivalent pair both 0; antivalent NO 0 (see disagrees for NC). */
static bool pair_open(uint16_t raw, unsigned pair)
{
    bool a = pair_a(raw, pair);
    bool b = pair_b(raw, pair);

    return is_equivalent(pair) ? (!a && !b) : !a;
}

void pg_inputs_init(struct pg_inputs *in)
{
    memset(in, 0, sizeof(*in));
    in->stop_now = true;
}

void pg_inputs_update(struct pg_inputs *in, uint16_t raw, uint32_t now_ms)
{
    in->raw = raw;

    for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair++) {
        if (!disagrees(raw, pair)) {
            in->discrep[pair] = false;
            continue;
        }
        if (in->fault[pair]) {
            continue;
        }
        if (!in->discrep[pair]) {
            in->discrep[pair] = true;
            in->t0_ms[pair] = now_ms;
            continue;
        }
        if ((uint32_t)(now_ms - in->t0_ms[pair]) > PG_DISCREPANCY_MS) {
            in->fault[pair] = true;
            in->cleared_open[pair] = false;
            in->lamp_reset = true;
        }
    }

    /* Section 5 E1: after a fault the pair must be seen both open, then both closed. */
    for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair++) {
        if (!in->fault[pair]) {
            continue;
        }
        if (!in->cleared_open[pair] && pair_open(raw, pair)) {
            in->cleared_open[pair] = true;
        } else if (in->cleared_open[pair] && pair_closed(raw, pair)) {
            in->cleared_closed[pair] = true;
        }
    }

    in->stop_now = !pair_closed(raw, PG_PAIR_ESTOP) || !pair_closed(raw, PG_PAIR_OSSD);
    in->two_hand_ok[0] = !disagrees(raw, PG_PAIR_TH_L);
    in->two_hand_ok[1] = !disagrees(raw, PG_PAIR_TH_R);
}

bool pg_inputs_reset_edge(struct pg_inputs *in, bool reset_now, bool reset_prev)
{
    if (!reset_prev || reset_now) {
        return false;
    }
    bool any = false;

    for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair++) {
        bool ready = in->fault[pair] && in->cleared_open[pair] && in->cleared_closed[pair];

        if (!ready) {
            continue;
        }
        in->fault[pair] = false;
        in->discrep[pair] = false;
        in->cleared_open[pair] = false;
        in->cleared_closed[pair] = false;
        any = true;
    }
    if (any) {
        in->lamp_reset = pg_inputs_faulted(in);
    }
    return any;
}

bool pg_inputs_clear(const struct pg_inputs *in)
{
    for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair++) {
        if (in->fault[pair] || in->discrep[pair]) {
            return false;
        }
    }
    return true;
}

bool pg_inputs_stop_now(const struct pg_inputs *in)
{
    return in->stop_now;
}

bool pg_inputs_faulted(const struct pg_inputs *in)
{
    for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair++) {
        if (in->fault[pair]) {
            return true;
        }
    }
    return false;
}

bool pg_inputs_waiting_reset(const struct pg_inputs *in)
{
    for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair++) {
        if (in->fault[pair] && in->cleared_open[pair] && in->cleared_closed[pair]) {
            return true;
        }
    }
    return false;
}