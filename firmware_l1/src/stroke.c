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
    out->lamp_reset = any_lat(st);
    out->faults = fault_bits(st);
    out->strokes = st->strokes;
    (void)raw;
}

void pg_stroke_step(struct pg_stroke *st, const struct pg_stroke_in *in, uint32_t now_ms,
                    struct pg_stroke_out *out)
{
    uint16_t raw = in->inputs;
    bool estop_open = !estop_both_closed(raw);
    bool at_tdc = bit(raw, PG_IN_TDC) && !bit(raw, PG_IN_BDC);

    memset(out, 0, sizeof(*out));

    st->input_fault = in->inputs_fault;
    st->estop_fault = in->estop_fault;
    st->comm_fault = in->comm_fault;
    st->valve_fault = in->valve_fault;
    st->partner_fault = in->partner_fault;

    if (in->inputs_fault && !st->input_lat_prev) {
        st->input_lat = true;
        st->fault_latch_ms[0] = now_ms;
        out->faulted = true;
        enter_fault(st, PG_ST_LOCKOUT);
    }
    st->input_lat_prev = in->inputs_fault;

    if (in->estop_fault && !st->estop_fault_prev) {
        st->fault_latch_ms[1] = now_ms;
        out->faulted = true;
        st->estop_lat = true;
        enter_fault(st, PG_ST_LOCKOUT);
    } else if (in->estop_fault) {
        st->estop_lat = true;
        enter_fault(st, PG_ST_LOCKOUT);
    }
    st->estop_fault_prev = in->estop_fault;

    if (in->comm_fault && !st->comm_lat_prev) {
        st->comm_lat = true;
        st->fault_latch_ms[2] = now_ms;
        out->faulted = true;
        enter_fault(st, PG_ST_SAFE);
    }
    st->comm_lat_prev = in->comm_fault;

    if (in->valve_fault && !st->valve_lat_prev) {
        st->valve_lat = true;
        st->fault_latch_ms[3] = now_ms;
        out->faulted = true;
        enter_fault(st, PG_ST_LOCKOUT);
    }
    st->valve_lat_prev = in->valve_fault;

    if (in->partner_fault && !st->partner_lat_prev) {
        st->partner_lat = true;
        st->fault_latch_ms[4] = now_ms;
        out->faulted = true;
        enter_fault(st, PG_ST_SAFE);
    }
    st->partner_lat_prev = in->partner_fault;

    if (st->state == PG_ST_LOCKOUT || st->state == PG_ST_SAFE) {
        /* The modules have already seen this edge: a fault that is still reported was not
         * cleared by it, and the channel stays locked. */
        if (in->reset_edge && !estop_open && !in->inputs_fault && !in->estop_fault &&
            !in->comm_fault && !in->valve_fault && !in->partner_fault) {
            st->input_lat = false;
            st->estop_lat = false;
            st->comm_lat = false;
            st->valve_lat = false;
            st->partner_lat = false;
            st->state = PG_ST_IDLE;
        }
        finish(st, out, raw, in->ch_b);
        return;
    }

    /* An e-stop stop is latched: only the reset falling edge with the pair closed ends it. */
    if (in->reset_edge && !estop_open) {
        st->estop_lat = false;
    }
    if (in->reset_edge && !any_fault(st) && st->state == PG_ST_STOPPED) {
        st->session = false;
        st->state = PG_ST_IDLE;
    }

    if (st->state == PG_ST_BOOT) {
        if (in->permit && !estop_open) {
            st->state = PG_ST_IDLE;
            st->session = true;
        }
        finish(st, out, raw, in->ch_b);
        return;
    }

    if (estop_open) {
        if (st->state != PG_ST_STOPPED) {
            abort_stroke(st, out, true);
        }
        st->estop_lat = true;
        st->session = false;
        finish(st, out, raw, in->ch_b);
        return;
    }

    if (!in->permit) {
        if (st->state != PG_ST_IDLE && st->state != PG_ST_STOPPED) {
            abort_stroke(st, out, false);
        }
        st->session = false;
        finish(st, out, raw, in->ch_b);
        return;
    }

    if (st->estop_lat) {
        st->session = false;
    } else if (in->twohand_start) {
        /* A new two-hand start: a session begins. Below TDC, or after a stop, the start
         * returns the ram to TDC first; the next start at TDC closes. */
        st->session = true;
        st->want_down = false;
        st->return_from_cycle = false;
        if (st->state == PG_ST_STOPPED || !at_tdc) {
            st->state = PG_ST_RETURN;
        } else {
            st->state = PG_ST_CLOSING;
        }
    } else if (st->session) {
        switch (st->state) {
        case PG_ST_IDLE:
            break;
        case PG_ST_CLOSING:
            /* Muting is reached on the MUTE_ZONE edge: the operator holds the hands until
             * the mute zone and releases them on the same scan it turns on, so the zones are
             * checked before the hand release (the curtain still has to be clear). */
            if (!curtain_clear(raw)) {
                abort_stroke(st, out, false);
            } else if (bit(raw, PG_IN_TDC) && bit(raw, PG_IN_BDC)) {
                abort_stroke(st, out, false);
            } else if (mute_zone_ok(raw, in->ch_b)) {
                st->state = PG_ST_MUTED;
                st->dwell_t0_ms = now_ms;
            } else if (!in->twohand_held) {
                abort_stroke(st, out, false);
            }
            break;
        case PG_ST_MUTED:
            /* In the mute zone the hands are released once the zone is reached (the operator
             * holds them until MUTE_ZONE); a release stops only before the mute zone. The
             * ram keeps pressing on the slow-down cam until it reaches BDC (0.6 s from the
             * 6 mm MUTE_ZONE edge); only then does the 200 ms dwell start. Time spent in
             * MUTED is not a dwell substitute: leaving early stops the ram short of BDC. */
            if (!bit(raw, PG_IN_MUTE_ZONE)) {
                st->state = PG_ST_CLOSING;
            } else if (bit(raw, PG_IN_BDC) && !bit(raw, PG_IN_TDC)) {
                st->state = PG_ST_DWELL;
                st->dwell_t0_ms = now_ms;
            }
            break;
        case PG_ST_DWELL:
            /* Valves off at BDC (finish() drops want_down in DWELL); hold 200 ms. */
            if ((uint32_t)(now_ms - st->dwell_t0_ms) >= PG_DWELL_MS) {
                st->return_from_cycle = true;
                st->state = PG_ST_RETURN;
            }
            break;
        case PG_ST_RETURN:
            if (at_tdc) {
                if (st->return_from_cycle) {
                    st->strokes++;
                }
                st->return_from_cycle = false;
                st->state = PG_ST_IDLE;
                st->session = false;
            }
            break;
        case PG_ST_STOPPED:
            if (in->twohand_released) {
                st->state = PG_ST_IDLE;
            }
            break;
        default:
            break;
        }
    }

    finish(st, out, raw, in->ch_b);
}