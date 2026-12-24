/* TODO 7 (crossmon.c): Cross-monitoring.
 * Build this channel's XSTATE frames and check the partner's frames and sequence. Compare
 * the partner's accepted inputs, state and valve decision with this channel's; a valve
 * decision conflict or partner silence beyond the cross-monitor limit faults to SAFE until
 * the reset falling edge.
 */
#include "crossmon.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

void pg_crossmon_init(struct pg_crossmon *cm, bool ch_b, uint32_t now_ms)
{
    memset(cm, 0, sizeof(*cm));
    cm->ch_b = ch_b;
    cm->tx_conn = ch_b ? PG_CONN_B_A : PG_CONN_A_B;
    cm->rx_conn = ch_b ? PG_CONN_A_B : PG_CONN_B_A;
    cm->silent_since_ms = now_ms;
    cm->last_valid_ms = now_ms;
}

void pg_crossmon_build(struct pg_crossmon *cm, uint16_t inputs, uint8_t state, uint8_t outputs,
                       uint16_t faults, uint8_t *out)
{
    (void)cm;
    (void)inputs;
    (void)state;
    (void)outputs;
    (void)faults;
    memset(out, 0, PG_XSTATE_LEN);
}

bool pg_crossmon_rx(struct pg_crossmon *cm, const uint8_t *pdu, size_t len, uint32_t now_ms)
{
    (void)cm;
    (void)pdu;
    (void)len;
    (void)now_ms;
    return false;
}

bool pg_crossmon_compare(struct pg_crossmon *cm, bool self_valve_down, uint32_t now_ms)
{
    (void)cm;
    (void)self_valve_down;
    (void)now_ms;
    return false;
}

bool pg_crossmon_fault(const struct pg_crossmon *cm)
{
    (void)cm;
    return false;
}

bool pg_crossmon_partner_lost(const struct pg_crossmon *cm)
{
    (void)cm;
    return false;
}

bool pg_crossmon_reset_edge(struct pg_crossmon *cm)
{
    (void)cm;
    return false;
}
