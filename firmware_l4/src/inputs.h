/* PressGuard dual-channel inputs (spec section 3 and 6, TODO 3).
 *
 * Equivalent pairs (ESTOP_1/ESTOP_2 NC, OSSD_1/OSSD_2) must agree. Antivalent pairs
 * (TH_L_NO/TH_L_NC, TH_R_NO/TH_R_NC): pressed is NO closed and NC open; a released pair has
 * NO open, with NC open or closed; a disagreement is both contacts closed together. A
 * disagreement longer than 50 ms is a discrepancy fault, latched until the pair has been seen
 * in its open/released state, then in its valid closed/healthy state, and then on the falling
 * edge of RESET (spec section 5, E1): for an equivalent pair both contacts open then both
 * closed/healthy; for an antivalent pair released (NO open, NC open or closed) then pressed
 * valid (NO closed and NC open). "Any channel open" stops at
 * once: the ESTOP or OSSD pair not both closed raises the stop output immediately, with no
 * discrepancy wait.
 */
#ifndef PG_INPUTS_H
#define PG_INPUTS_H

#include <stdbool.h>
#include <stdint.h>

#include "pressguard.h"

enum pg_pair {
    PG_PAIR_ESTOP = 0,
    PG_PAIR_OSSD,
    PG_PAIR_TH_L,
    PG_PAIR_TH_R,
    PG_PAIR_COUNT,
};

struct pg_inputs {
    bool fault[PG_PAIR_COUNT];       /* latched discrepancy fault */
    bool discrep[PG_PAIR_COUNT];     /* timer running, not yet past 50 ms */
    uint32_t t0_ms[PG_PAIR_COUNT];   /* when the current disagreement started */
    bool cleared_open[PG_PAIR_COUNT];  /* faulted pair seen in its open/released state */
    bool cleared_closed[PG_PAIR_COUNT]; /* ... then in its valid closed/healthy state; reset edge clears */
    bool lamp_reset;                 /* a fault is latched (set at the latch, off when it clears) */
    bool stop_now;                   /* ESTOP or OSSD pair not both closed (stop at once) */
    bool two_hand_ok[2];             /* left/right antivalent pair agrees right now */
    uint16_t raw;                    /* last input word */
};

void pg_inputs_init(struct pg_inputs *in);

/* Feed the current input word at now_ms. */
void pg_inputs_update(struct pg_inputs *in, uint16_t raw, uint32_t now_ms);

/* RESET edges for fault recovery: a falling edge (release) after the open/released then
 * valid closed/healthy sequence clears a latched discrepancy fault. Rising edges never clear. */
bool pg_inputs_reset_edge(struct pg_inputs *in, bool reset_now, bool reset_prev);

/* True when a channel may start a stroke: no latched fault and no disagreement in progress. */
bool pg_inputs_clear(const struct pg_inputs *in);

/* True when a safety pair is open right now (stop at once). */
bool pg_inputs_stop_now(const struct pg_inputs *in);

/* True when any latched fault is present (channel LOCKOUT). */
bool pg_inputs_faulted(const struct pg_inputs *in);

/* True when a fault is latched and the pair has been open/released then valid closed/healthy
 * and is waiting for the reset falling edge to clear it. */
bool pg_inputs_waiting_reset(const struct pg_inputs *in);

#endif