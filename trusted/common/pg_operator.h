/* PressGuard operator and input faults (spec sections 4 and 5, ps-03a).
 *
 * Trusted side only: the table-driven operator (O1-O8) and the welded/stuck input faults
 * (E1-E3) as one 1 ms state machine next to the press plant (pg_press.h). The caller owns the
 * press contacts and calls pg_op_step() before its own press step, applies the returned stuck
 * masks with pg_op_apply_faults() to pg_press_inputs(), and starts the press curtain from
 * pg_op_curtain_break(). Pure C11: no Zephyr, no allocation, no printing, no libm.
 *
 * Two layers share the press: the hand episodes (O1 two-hand stroke, O5, O6, O2's hand and
 * reset) drive the two-hand contacts, and the one-shot overlay events (O2, O3, O4, O7, O8,
 * E1-E3) wait for the press condition of their row and act on the running stroke.
 */
#ifndef PG_OPERATOR_H
#define PG_OPERATOR_H

#include <stdbool.h>
#include <stdint.h>

#include "pg_press.h"

#define PG_OP_MAX_EVENTS 48u

/* Operator event ids (same numbering as pg_op_table.h). */
#define PG_OP_O1 1u
#define PG_OP_O2 2u
#define PG_OP_O3 3u
#define PG_OP_O4 4u
#define PG_OP_O5 5u
#define PG_OP_O6 6u
#define PG_OP_O7 7u
#define PG_OP_O8 8u
#define PG_OP_E1 9u
#define PG_OP_E2 10u
#define PG_OP_E3 11u
#define PG_OP_AUTO 12u /* trusted recovery stroke (not an operator-plan event) */
#define PG_OP_O9 13u   /* two-hand start just inside the 500 ms window (drawn 440-480 ms) */
#define PG_OP_D1 14u   /* discrepancy pulse just inside the 50 ms limit (drawn 32-43 ms) */
#define PG_OP_D2 15u   /* discrepancy pulse just outside the 50 ms limit (drawn 58-74 ms) */
#define PG_OP_A1 16u   /* anti-tie-down: release right, re-press while left held */
#define PG_OP_RESET 17u /* reset pulse, param = hold ms */
#define PG_OP_C1 18u   /* N cross-monitor conflict probe start */
#define PG_OP_O1_RETURN 19u /* O1 return-to-TDC recovery start after A1 (ps-11) */

/* Timing constants, ms (spec sections 4 and 5). */
#define PG_OP_CONTACT_MS 3u        /* NO/NC contacts change 3 ms apart */
#define PG_OP_MAX_APART_MS 120u    /* normal two-hand offset: 0-120 ms */
#define PG_OP_RESET_MS 300u        /* reset pressed 300 ms */
#define PG_OP_O2_TRAVEL_MS 125u    /* hand reaches the danger zone 125 ms after the break */
#define PG_OP_O2_STAY_MS 2000u     /* and stays there 2 s */
#define PG_OP_RESTART_GAP_MS 50u   /* reset low for a scan/frame before the new hands */
#define PG_OP_O5_APART_MS 600u     /* default O5 apart when no table param is given */
#define PG_OP_O6_LEAD_MS 1500u     /* O6: left held 1.5 s before the right press */
#define PG_OP_O6_PRESS_MS 150u     /* O6: one right press lasts this long */
#define PG_OP_O6_GAP_MS 200u       /* O6: right released, then pressed again */
#define PG_OP_O7_HOLD_MS 400u      /* O7: the right hand stays this long, then release + reset */
#define PG_OP_O8_ESTOP_MS 300u     /* O8: e-stop held, then released */
#define PG_OP_O8_HANDS_MS 200u     /* O8: both buttons stay pressed this long after the e-stop */
#define PG_OP_O8_RESET_MS 1000u    /* O8: reset held 1 s, then released */
#define PG_OP_O8_TRY_MS 600u        /* O8: two-hand start this long after the e-stop, reset held */
#define PG_OP_O8_RESTART_MS 200u   /* O8: new two-hand start after the reset falling edge */
#define PG_OP_CURTAIN_MS 200u      /* O3/O4: the beam is broken for 200 ms */
#define PG_OP_E_LEAD_MS 50u        /* E1-E3: the fault shows 50 ms after the trigger time */
#define PG_OP_E_HOLD_MS 500u       /* E1-E3: the stuck contact disagrees this long */
#define PG_OP_E_HANDS_MS 200u      /* E1/E3: buttons held after the fault; E2: pressed after it */
#define PG_OP_E_OPEN_MS 100u       /* E1-E3: both contacts open, then closed, for this long */
#define PG_OP_E_TRY_MS 250u        /* E1-E3: the two-hand start before the reset */
#define PG_OP_R1_TRY 0x8000u        /* R1 parameter flag: a two-hand start follows the reset */
#define PG_OP_R1_TRY_GAP_MS 200u   /* R1: that start comes this long after the falling edge */
#define PG_OP_STROKE_MAX_MS 3600u  /* one normal stroke: closing 3.6 s from the two-hand start */
#define PG_OP_SKIP_WINDOW_MS 3000u /* an overlay with no press condition for 3 s is skipped */
#define PG_OP_HOLD_MAX_MS 1000u    /* a held episode that never reaches MUTE_ZONE is released */
#define PG_OP_CYCLE_MS 4500u       /* segment E: a normal stroke every 4.5 s from 1.5 s */
#define PG_OP_READY_SETTLE_MS 100u /* ps-11: O9/A1/D1/D2/C1 wait this long after the press is at rest at TDC with both hands released */

/* Stuck input masks applied on top of pg_press_inputs(): a set bit forces that INPUT bit on
 * (welded closed / OSSD stuck on) or off. */
struct pg_op_faults {
    uint16_t stuck_on;
    uint16_t stuck_off;
};

struct pg_op_event {
    uint32_t t_ms;     /* event time, ms since power-on */
    uint8_t id;        /* PG_OP_O1..PG_OP_E3 */
    uint16_t apart_ms; /* O1: hands-apart ms (0-120); O5/O9/O5/C1 apart; D1/D2 duration; R1 hold */
    uint8_t seed;      /* O1 (bits 15..8 of the table param): draws the order of the hands */
};

struct pg_op;
typedef void (*pg_op_cb)(void *ctx, uint32_t t_ms, const char *line);

enum pg_op_phase {
    OP_PHASE_IDLE = 0,
    OP_PHASE_APART, /* first hand down, the second comes apart_ms later */
    OP_PHASE_HOLD,  /* two-hand start accepted, hands held until MUTE_ZONE (or hold_ms) */
    OP_PHASE_O2_HAND,  /* hand through the curtain, 125 ms after the break for 2 s */
    OP_PHASE_O2_RESET, /* hand released, reset pressed 300 ms */
};

/* One overlay event (O2, O3, O4, O7, O8, E1-E3) latched from the table. */
struct pg_op_overlay {
    bool active;
    uint8_t id;
    uint32_t t0;    /* table time */
    uint32_t t_aux; /* condition-seen time / fault start */
    uint32_t t_break;
    uint8_t step;
    bool hand_announced; /* O2: hand_at_hazard emitted */
    bool reset_on;
    uint8_t reset_plan; /* 0 press at t_reset, 1 release, 2 done, 3 none */
    uint16_t reset_hold;
    uint32_t t_reset;
    uint16_t duration_ms; /* D1/D2 pulse duration; R1 reset hold */
};

/* An overlay event waiting for the current one to end (one overlay runs at a time; a new one
 * must not be lost when it lands during another). */
struct pg_op_pending {
    uint32_t t0;  /* table time, the skip window counts from here */
    uint8_t id;
    uint16_t duration_ms;
};

struct pg_op {
    struct pg_op_event events[PG_OP_MAX_EVENTS];
    unsigned n;
    unsigned next; /* index of the next table event to react to */
    struct pg_op_pending pending[PG_OP_MAX_EVENTS];
    unsigned npending;

    enum pg_op_phase phase;
    unsigned id;      /* episode driving the hand contacts (O1, O2, O5, O6) */
    uint32_t t0;      /* episode start, ms */
    uint32_t t_aux;   /* phase start (O6 press steps) */
    uint32_t t_hand;  /* O2: hand at the hazard time */
    uint32_t apart;   /* active two-hand apart, ms */
    uint32_t seed;    /* O1 draw state */
    uint32_t hold_ms; /* the second hand's release time, ms after t0 (0 = until MUTE_ZONE) */
    uint32_t stage_apart; /* O2/O7: hands-apart / scratch value carried to the next start */
    uint8_t step;     /* O6: right-hand press step */
    bool left_first;
    bool estop_open;  /* O8: e-stop pressed */
    bool reset_on;
    uint8_t reset_plan;
    uint16_t reset_hold;
    uint32_t t_reset;

    bool left_down;
    bool right_down;
    bool left_phase;
    bool right_phase;
    bool left_pressed;
    bool right_pressed;

    bool curtain;      /* beam driven broken by an overlay */
    bool curtain_seq;  /* the break belongs to the O3/O4 overlay */
    uint16_t force_on;
    uint16_t force_off;

    struct pg_op_overlay ov;
    bool cycle;        /* segment E: generate normal two-hand strokes without O1 table entries */
    uint32_t cycle_next;

    /* Trusted AUTO event (ps-05): a reset pulse, a return to TDC if below it, then a closing
     * stroke held until the mute zone/BDC/stop; used by N to keep a stroke under each F event. */
    bool auto_active;
    bool auto_recover; /* AUTO param 1: reset and return to TDC only, no closing stroke */
    uint8_t auto_step;
    uint32_t auto_t0;
    uint32_t auto_aux;
    bool evt_reset_on;

    struct pg_op_faults faults;
    pg_op_cb cb;
    void *cb_ctx;
    uint32_t now;

    /* ps-11: state-anchored events wait for the observed stop state (TDC, at rest, hands released) */
    bool ready_track;
    uint32_t ready_since_ms;
    bool a1_done_track;
    uint32_t a1_done_ms;
};

/* Load the table (copied, sorted by time). The callback receives the EVT text without the
 * leading "EVT t_ms " (e.g. "curtain_break elem=O3"); it may be NULL. */
void pg_op_init(struct pg_op *op, const struct pg_op_event *events, unsigned n, pg_op_cb cb, void *ctx);

/* One 1 ms step. *pr is the press state of this millisecond (before its own step); *c is the
 * caller's contacts: the hand and reset fields are written here, estop and io_healthy stay;
 * out receives the stuck masks. */
void pg_op_step(struct pg_op *op, uint32_t t_ms, const struct pg_press *pr, struct pg_contacts *c,
                struct pg_op_faults *out);

/* INPUT word with the fault masks applied. */
uint16_t pg_op_apply_faults(uint16_t inputs, const struct pg_op_faults *f);

/* True on the millisecond the operator breaks the light curtain (O2/O3/O4); one-shot. */
bool pg_op_curtain_break(struct pg_op *op, const struct pg_op_faults *f);

/* Fill op->events from a flash table (pg_op_table.h layout): count at word 0, then per event
 * t_ms and id << 16 | param. Keeps op's callback. Returns the count loaded. */
unsigned pg_op_load_table(struct pg_op *op, const volatile uint32_t *table, unsigned max_words);

#endif