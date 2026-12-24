/* TODO 8 (scan.c): 4 ms scan.
 * Given: start-up, the two receive paths, and send_due(), which builds the OUTPUT, XSTATE and STATUS
 * telegrams when they are due. Write: pg_scan(), which calls the seven modules in the right order.
 */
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

/* Reports the scan's result and builds the telegrams that are due in this slot. */
static void send_due(struct pg_scan *s, uint32_t now_ms, uint16_t raw,
                     const struct pg_stroke_out *so, uint8_t outputs, struct pg_scan_out *out)
{
    out->outputs = outputs;
    out->state = so->state;
    out->faults = so->faults;
    out->last_comm_error = s->sup.last_error;
    out->comm_error_count = s->sup.error_count;
    out->strokes = so->strokes;
    out->send_xstate = due(now_ms, &s->next_xstate_ms, PG_XLINK_MS);
    out->send_output = due(now_ms, &s->next_output_ms, PG_TELEGRAM_MS);
    out->send_status = due(now_ms, &s->next_status_ms, PG_STATUS_MS);

    if (out->send_xstate) {
        pg_crossmon_build(&s->crossmon, raw, so->state, outputs, so->faults, out->xstate);
    }
    if (out->send_output) {
        struct pg_output po;

        po.seq = s->out_seq++;
        po.outputs = outputs;
        po.ch_status = so->state;
        pg_output_build(&po, s->ch_b ? PG_CONN_B_IO : PG_CONN_A_IO, out->output_pdu);
    }
    if (out->send_status) {
        struct pg_status st;

        st.state = so->state;
        st.faults = so->faults;
        st.last_comm_error = s->sup.last_error;
        st.comm_error_count = s->sup.error_count;
        st.strokes = so->strokes;
        pg_status_build(&st, out->status);
    }
}

void pg_scan(struct pg_scan *s, uint32_t now_ms, struct pg_scan_out *out)
{
    struct pg_stroke_out so = {.state = PG_ST_BOOT};
    uint16_t raw = s->last_inputs;
    uint8_t outputs = 0;

    memset(out, 0, sizeof(*out));
    s->now_ms = now_ms;

    /* TODO 8: poll the watchdog, update the inputs and the two-hand logic, find the RESET
     * falling edge and give it to every module that clears a fault on it, run the valve monitor
     * (once armed), fill struct pg_stroke_in (no start while the partner is locked out), step the stroke machine, form the output word and
     * let the cross-monitor compare the valve decision. Keep what the next scan needs. */
    (void)spool_bit;

    send_due(s, now_ms, raw, &so, outputs, out);
}
