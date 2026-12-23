/* TODO 8 (scan.c): 4 ms scan.
 * Compose supervision, inputs, two-hand, stroke, valve monitor and cross-monitor into one
 * scan that builds this channel's OUTPUT word, XSTATE PDU and periodic HMI STATUS report with
 * the classified last communication error and count. The safe default reports BOOT with all
 * outputs off and nothing to send.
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
    pg_sup_init(&s->sup, ch_b ? PG_CONN_IO_B : PG_CONN_IO_A, now_ms);
    pg_inputs_init(&s->inputs);
    pg_twohand_init(&s->twohand);
    pg_stroke_init(&s->stroke);
    pg_valvemon_init(&s->valvemon);
    pg_crossmon_init(&s->crossmon, ch_b, now_ms);
}

struct pg_sup_result pg_scan_input(struct pg_scan *s, const uint8_t *pdu, size_t len,
                                   uint32_t now_ms)
{
    (void)s;
    (void)pdu;
    (void)len;
    (void)now_ms;
    struct pg_sup_result r = {PG_CLASS_OK, false, false, PG_ERR_NONE};
    return r;
}

bool pg_scan_xstate(struct pg_scan *s, const uint8_t *pdu, size_t len, uint32_t now_ms)
{
    (void)s;
    (void)pdu;
    (void)len;
    (void)now_ms;
    return false;
}

void pg_scan(struct pg_scan *s, uint32_t now_ms, struct pg_scan_out *out)
{
    (void)s;
    (void)now_ms;
    memset(out, 0, sizeof(*out));
    out->state = PG_ST_BOOT;
}