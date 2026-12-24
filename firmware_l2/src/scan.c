#include "scan.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

void pg_scan_init(struct pg_scan *s, bool ch_b, uint32_t now_ms)
{
    memset(s, 0, sizeof(*s));
    s->ch_b = ch_b;
    s->now_ms = now_ms;
    s->next_xstate_ms = now_ms;
    s->next_output_ms = now_ms;
    s->next_status_ms = now_ms;
    pg_sup_init(&s->sup, ch_b ? PG_CONN_IO_B : PG_CONN_IO_A, now_ms);
    pg_inputs_init(&s->inputs);
    pg_twohand_init(&s->twohand);
    pg_stroke_init(&s->stroke);
    pg_valvemon_init(&s->valvemon);
    pg_crossmon_init(&s->crossmon, ch_b, now_ms);
}

static bool due(uint32_t now, uint32_t *next, uint32_t period)
{
    if ((int32_t)(now - *next) >= 0) {
        *next += period;
        return true;
    }
    return false;
}

static bool spool_bit(const struct pg_scan *s, uint16_t raw)
{
    return (raw & (s->ch_b ? PG_IN_VALVE_B_CLOSED : PG_IN_VALVE_A_CLOSED)) != 0u;
}

struct pg_sup_result pg_scan_input(struct pg_scan *s, const uint8_t *pdu, size_t len,
                                   uint32_t now_ms)
{
    struct pg_sup_result r = pg_sup_feed(&s->sup, pdu, len, now_ms);

    if (r.valid) {
        struct pg_input pdu_in;

        if (pg_input_check(pdu, len, s->sup.conn_id, &pdu_in)) {
            s->last_inputs = pdu_in.inputs;
        }
    }
    return r;
}

bool pg_scan_xstate(struct pg_scan *s, const uint8_t *pdu, size_t len, uint32_t now_ms)
{
    return pg_crossmon_rx(&s->crossmon, pdu, len, now_ms);
}

void pg_scan(struct pg_scan *s, uint32_t now_ms, struct pg_scan_out *out)
{
    struct pg_stroke_in sin;
    struct pg_stroke_out so;
    uint16_t raw = s->last_inputs;
    bool reset_now;
    bool reset_edge;
    uint8_t outputs;

    memset(out, 0, sizeof(*out));
    s->now_ms = now_ms;

    (void)pg_sup_poll_timeout(&s->sup, now_ms);

    pg_inputs_update(&s->inputs, raw, now_ms);
    /* The two-hand buttons count only while their antivalent pair agrees (no discrepancy). */
    bool th_start = pg_twohand_update(&s->twohand,
                                      (raw & PG_IN_TH_L_NO) != 0u && s->inputs.two_hand_ok[0],
                                      (raw & PG_IN_TH_R_NO) != 0u && s->inputs.two_hand_ok[1], now_ms);
    reset_now = (raw & PG_IN_RESET) != 0u;
    reset_edge = s->booted && s->reset_prev && !reset_now;

    if (reset_edge) {
        (void)pg_inputs_reset_edge(&s->inputs, reset_now, s->reset_prev);
        (void)pg_twohand_stop(&s->twohand);
        (void)pg_sup_reset_edge(&s->sup, reset_now, s->reset_prev);
        (void)pg_valvemon_reset_edge(&s->valvemon, (s->last_outputs & PG_OUT_VALVE_DOWN) != 0u,
                                     spool_bit(s, raw));
        (void)pg_crossmon_reset_edge(&s->crossmon);
    }

    memset(&sin, 0, sizeof(sin));
    sin.inputs = raw;
    sin.ch_b = s->ch_b;
    sin.permit = pg_sup_ok(&s->sup) && !pg_sup_passivated(&s->sup);
    /* A partner that is locked out may have a down valve that no longer closes: this channel's
     * valve is then the only one that holds the ram, and no start may open it. */
    sin.twohand_start = th_start && s->crossmon.partner_state != PG_ST_LOCKOUT &&
                        s->crossmon.partner_state != PG_ST_SAFE;
    sin.twohand_held = pg_twohand_held(&s->twohand);
    sin.twohand_released = pg_twohand_released(&s->twohand);
    sin.inputs_fault = pg_inputs_faulted(&s->inputs);
    sin.comm_fault = pg_sup_passivated(&s->sup);
    /* The plant's spool switches read open from boot until a spool has closed once, while the
     * valve is commanded off; judging a switch that has never read closed before the channel's
     * first command would latch LOCKOUT at boot. Arm the monitor on the first closed switch
     * (or the first down command); from then on a switch that disagrees for over 30 ms faults
     * as usual (the gate model closes both switches at boot, so it is armed from the start). */
    s->valve_armed = s->valve_armed || spool_bit(s, raw) ||
                     (s->last_outputs & PG_OUT_VALVE_DOWN) != 0u;
    sin.valve_fault = s->valve_armed ? pg_valvemon_update(&s->valvemon,
                                                          (s->last_outputs & PG_OUT_VALVE_DOWN) != 0u,
                                                          spool_bit(s, raw), now_ms)
                                     : false;
    sin.partner_fault = pg_crossmon_fault(&s->crossmon);
    sin.reset_edge = reset_edge;

    pg_stroke_step(&s->stroke, &sin, now_ms, &so);

    outputs = 0;
    if (so.valve_down) {
        outputs |= PG_OUT_VALVE_DOWN;
    }
    if (so.valve_up) {
        outputs |= PG_OUT_VALVE_UP;
    }
    if (so.lamp_lockout) {
        outputs |= PG_OUT_LAMP_LOCKOUT;
    }
    if (so.lamp_reset) {
        outputs |= PG_OUT_LAMP_RESET;
    }

    (void)pg_crossmon_compare(&s->crossmon, (outputs & PG_OUT_VALVE_DOWN) != 0u, now_ms);

    s->last_outputs = outputs;
    s->reset_prev = reset_now;
    s->booted = true;

    out->outputs = outputs;
    out->state = so.state;
    out->faults = so.faults;
    out->last_comm_error = s->sup.last_error;
    out->comm_error_count = s->sup.error_count;
    out->strokes = so.strokes;
    out->send_xstate = due(now_ms, &s->next_xstate_ms, PG_XLINK_MS);
    out->send_output = due(now_ms, &s->next_output_ms, PG_TELEGRAM_MS);
    out->send_status = due(now_ms, &s->next_status_ms, PG_STATUS_MS);

    if (out->send_xstate) {
        pg_crossmon_build(&s->crossmon, raw, so.state, outputs, so.faults, out->xstate);
    }
    if (out->send_output) {
        struct pg_output po;

        po.seq = s->out_seq++;
        po.outputs = outputs;
        po.ch_status = so.state;
        pg_output_build(&po, s->ch_b ? PG_CONN_B_IO : PG_CONN_A_IO, out->output_pdu);
    }
    if (out->send_status) {
        struct pg_status st;

        st.state = so.state;
        st.faults = so.faults;
        st.last_comm_error = s->sup.last_error;
        st.comm_error_count = s->sup.error_count;
        st.strokes = so.strokes;
        pg_status_build(&st, out->status);
    }
    (void)reset_edge;
}