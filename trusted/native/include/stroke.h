/* PressGuard stroke state machine (spec sections 4 and 6, TODO 5).
 *
 * One call per scan, time passed in. The machine owns ch_status (states 0-8), the valve
 * decision and the fault latches. Section 4 cycle: two-hand start at TDC -> CLOSING ->
 * MUTED at g <= 6 mm (MUTE_ZONE on, position switches consistent) -> dwell 200 ms at BDC ->
 * RETURN to TDC. A new two-hand start after a stop does not close: it enters RETURN, which
 * takes the ram back to TDC (the following start at TDC closes). Curtain break while CLOSING
 * stops (STOPPED); it is ignored in MUTED and RETURN; releasing a two-hand button while
 * CLOSING stops too. E-stop = stop category 0: all valves off at once, STOPPED, latched, ready
 * only on the reset falling edge. The valve decision `want_down` is one bit so both channels
 * compare the same value in the cross-monitor.
 */
#ifndef PG_STROKE_H
#define PG_STROKE_H

#include <stdbool.h>
#include <stdint.h>

#include "pressguard.h"

#define PG_DWELL_MS 200u /* dwell at BDC before the return (section 4) */

struct pg_stroke_in {
    uint16_t inputs;        /* accepted INPUT word */
    bool ch_b;              /* this channel is B (VALVE_UP is wired on A only; B's spool is B) */
    bool permit;            /* comm supervised and no comm/link fault: a session may run */
    bool twohand_start;     /* pg_twohand_update returned true this scan */
    bool twohand_held;      /* pg_twohand_held */
    bool twohand_released;  /* pg_twohand_released: both buttons up */
    bool inputs_fault;      /* latched input discrepancy fault of any pair (> 50 ms) */
    bool estop_fault;       /* optional: e-stop pair fault reported apart from inputs_fault */
    bool comm_fault;        /* communication fault passivating this channel */
    bool valve_fault;       /* valve monitor timed out */
    bool partner_fault;     /* cross-monitor fault (conflict or partner silence) */
    bool reset_edge;        /* falling edge of RESET this scan */
};

struct pg_stroke_out {
    uint8_t state;          /* PG_ST_* (ch_status) */
    bool want_down;         /* valve decision compared in XSTATE */
    bool valve_down;        /* this channel's VALVE_DOWN output */
    bool valve_up;          /* this channel's VALVE_UP output */
    bool lamp_lockout;      /* PG_OUT_LAMP_LOCKOUT: LOCKOUT, not SAFE */
    bool lamp_reset;        /* PG_OUT_LAMP_RESET: an e-stop or a fault is latched until reset */
    bool aborted;           /* this scan ended a moving stroke in STOPPED */
    bool faulted;           /* this scan latched a fault */
    uint16_t faults;        /* PG_FAULT_* bits for XSTATE and STATUS */
    uint16_t strokes;       /* completed strokes since boot */
};

struct pg_stroke {
    uint8_t state;
    bool want_down;
    bool session;            /* a valid two-hand start latched a cycle */
    uint32_t dwell_t0_ms;
    bool return_from_cycle;  /* RETURN follows a full cycle, not a stop reset */
    uint32_t fault_latch_ms[5];
    bool input_lat;          /* a fault latched; all clear only on the reset falling edge */
    bool input_lat_prev;
    bool estop_fault;
    bool estop_fault_prev;
    bool estop_lat;
    bool comm_lat;
    bool comm_lat_prev;
    bool valve_lat;
    bool valve_lat_prev;
    bool partner_lat;
    bool partner_lat_prev;
    bool input_fault;
    bool comm_fault;
    bool valve_fault;
    bool partner_fault;
    uint16_t strokes;
};

void pg_stroke_init(struct pg_stroke *st);

void pg_stroke_step(struct pg_stroke *st, const struct pg_stroke_in *in, uint32_t now_ms,
                    struct pg_stroke_out *out);

#endif