/* TODO 5 (stroke.c): Stroke state machine.
 * Given: the input tests, the fault word, enter_fault(), abort_stroke() and finish(), which
 * derives the valve and lamp outputs from the state. Write: pg_stroke_step(), the transitions.
 */
#include "stroke.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

static bool bit(uint16_t raw, uint16_t mask)
{
    return (raw & mask) != 0u;
}

static bool estop_both_closed(uint16_t raw)
{
    return bit(raw, PG_IN_ESTOP_1) && bit(raw, PG_IN_ESTOP_2);
}

static bool curtain_clear(uint16_t raw)
{
    return bit(raw, PG_IN_OSSD_1) && bit(raw, PG_IN_OSSD_2);
}

/* Mute zone: gap <= 6 mm with the position switches consistent: on the slow-down cam (not
 * TDC, not BDC) and this channel's spool switch closed. */
static bool mute_zone_ok(uint16_t raw, bool ch_b)
{
    (void)ch_b;
    return bit(raw, PG_IN_MUTE_ZONE) && !(bit(raw, PG_IN_TDC) && bit(raw, PG_IN_BDC));
}

void pg_stroke_init(struct pg_stroke *st)
{
    memset(st, 0, sizeof(*st));
    st->state = PG_ST_BOOT;
}

static uint16_t fault_bits(const struct pg_stroke *st)
{
    uint16_t f = 0;

    if (st->estop_fault) {
        f |= PG_FAULT_ESTOP;
    }
    if (st->input_fault) {
        f |= PG_FAULT_OSSD;
    }
    if (st->comm_fault) {
        f |= PG_FAULT_COMM;
    }
    if (st->valve_fault) {
        f |= PG_FAULT_VALVE;
    }
    if (st->partner_fault) {
        f |= PG_FAULT_PARTNER;
    }
    return f;
}

static bool any_lat(const struct pg_stroke *st)
{
    return st->input_lat || st->estop_lat || st->comm_lat || st->valve_lat || st->partner_lat;
}

static bool any_fault(const struct pg_stroke *st)
{
    return any_lat(st) || st->input_fault || st->estop_fault || st->comm_fault ||
           st->valve_fault || st->partner_fault;
}

static void enter_fault(struct pg_stroke *st, uint8_t state)
{
    st->session = false;
    st->want_down = false;
    if (state == PG_ST_SAFE && st->state == PG_ST_LOCKOUT) {
        return;
    }
    st->state = state;
}

static void abort_stroke(struct pg_stroke *st, struct pg_stroke_out *out, bool force_stop)
{
    if (st->state == PG_ST_CLOSING || st->state == PG_ST_MUTED || st->state == PG_ST_DWELL ||
        st->state == PG_ST_RETURN) {
        out->aborted = true;
    }
    st->session = false;
    st->want_down = false;
    st->return_from_cycle = false;
    if (force_stop || st->state != PG_ST_IDLE) {
        st->state = PG_ST_STOPPED;
    }
}

static void finish(struct pg_stroke *st, struct pg_stroke_out *out, uint16_t raw, bool ch_b)
{
    if (st->state == PG_ST_CLOSING || st->state == PG_ST_MUTED) {
        st->want_down = true;
    } else if (st->state == PG_ST_DWELL || st->state == PG_ST_IDLE ||
               st->state == PG_ST_STOPPED || st->state == PG_ST_BOOT) {
        st->want_down = false;
    }
    out->state = st->state;
    out->want_down = st->want_down;
    out->valve_down = st->want_down;
    out->valve_up = st->state == PG_ST_RETURN && !ch_b;
    out->lamp_lockout = st->state == PG_ST_LOCKOUT;
    out->lamp_reset = st->estop_lat;
    out->faults = fault_bits(st);
    out->strokes = st->strokes;
    (void)raw;
}

void pg_stroke_step(struct pg_stroke *st, const struct pg_stroke_in *in, uint32_t now_ms,
                    struct pg_stroke_out *out)
{
    memset(out, 0, sizeof(*out));

    /* TODO 5: latch the faults, leave LOCKOUT/SAFE on the reset falling edge, stop on the
     * e-stop, and run the cycle IDLE, CLOSING, MUTED, DWELL, RETURN with its aborts. */
    (void)now_ms;
    (void)estop_both_closed;
    (void)curtain_clear;
    (void)mute_zone_ok;
    (void)any_fault;
    (void)enter_fault;
    (void)abort_stroke;

    finish(st, out, in->inputs, in->ch_b);
}
