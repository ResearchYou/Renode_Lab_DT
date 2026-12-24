#include "crossmon.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

void pg_crossmon_init(struct pg_crossmon *cm, bool ch_b, uint32_t now_ms)
{
    memset(cm, 0, sizeof(*cm));
    cm->ch_b = ch_b;
    /* The channel sends on its own direction (A sends PG_CONN_A_B, B sends PG_CONN_B_A); the
     * partner's id is the other one and is checked from its first frame on. */
    cm->tx_conn = ch_b ? PG_CONN_B_A : PG_CONN_A_B;
    cm->rx_conn = ch_b ? PG_CONN_A_B : PG_CONN_B_A;
    cm->silent_since_ms = now_ms;
    cm->last_valid_ms = now_ms;
}

void pg_crossmon_build(struct pg_crossmon *cm, uint16_t inputs, uint8_t state, uint8_t outputs,
                       uint16_t faults, uint8_t *out)
{
    struct pg_xstate xs;

    xs.seq = cm->seq++;
    xs.inputs = inputs;
    xs.state = state;
    xs.outputs = outputs;
    xs.faults = faults;
    pg_xstate_build(&xs, cm->tx_conn, out);
}

bool pg_crossmon_rx(struct pg_crossmon *cm, const uint8_t *pdu, size_t len, uint32_t now_ms)
{
    struct pg_xstate xs;

    /* The partner sends on its own direction: A -> B has PG_CONN_A_B, B -> A has PG_CONN_B_A.
     * The channel's own tx id is the other way round (A sends A_B), so the receiver's id is
     * the partner's direction. */
    if (!pg_xstate_check(pdu, len, cm->rx_conn, &xs)) {
        return false;
    }
    if (cm->synced && xs.seq != cm->expect) {
        cm->synced = false; /* the next good telegram sets the expected number again */
        return false;
    }
    cm->synced = true;
    cm->expect = (uint16_t)(xs.seq + 1u);
    if (!cm->seen_valid) {
        cm->silent_since_ms = now_ms;
    }
    cm->seen_valid = true;
    cm->last_valid_ms = now_ms;
    cm->partner_inputs = xs.inputs;
    cm->partner_state = xs.state;
    cm->partner_outputs = xs.outputs;
    cm->partner_faults = xs.faults;
    cm->partner_valve_down = (xs.outputs & PG_OUT_VALVE_DOWN) != 0u;
    /* A fresh partner frame is within the 20 ms window again; a latched fault needs reset. */
    return true;
}

bool pg_crossmon_compare(struct pg_crossmon *cm, bool self_valve_down, uint32_t now_ms)
{
    uint32_t since_newest = (uint32_t)(now_ms - cm->last_valid_ms);

    if (!cm->seen_valid) {
        cm->partner_lost = true;
        cm->conflict = false;
        if ((uint32_t)(now_ms - cm->silent_since_ms) > PG_CROSS_LIMIT_MS) {
            cm->silence_latched = true;
        }
        return !cm->silence_latched;
    }
    if (since_newest > PG_CROSS_LIMIT_MS) {
        if (!cm->silence_latched) {
            cm->silence_latched = true;
            cm->silence_ms = now_ms;
        }
        cm->partner_lost = true;
        cm->conflict = false;
        return false;
    }
    cm->partner_lost = false;
    if (cm->silence_latched) {
        return false;
    }

    /* A valve-decision conflict runs from the first scan it is seen until the partner's
     * frame agrees again; 20 ms or more latches SAFE/LOCKOUT. */
    if (self_valve_down != cm->partner_valve_down) {
        if (!cm->conflict) {
            cm->conflict = true;
            cm->conflict_since_ms = now_ms;
        } else if ((uint32_t)(now_ms - cm->conflict_since_ms) > PG_CROSS_LIMIT_MS &&
                   !cm->mismatch_latched) {
            cm->mismatch_latched = true;
            cm->mismatch_ms = now_ms;
        }
        return !cm->mismatch_latched;
    }
    cm->conflict = false;
    return !cm->mismatch_latched;
}

bool pg_crossmon_fault(const struct pg_crossmon *cm)
{
    return cm->mismatch_latched || cm->silence_latched;
}

bool pg_crossmon_partner_lost(const struct pg_crossmon *cm)
{
    return cm->partner_lost;
}

bool pg_crossmon_reset_edge(struct pg_crossmon *cm)
{
    if (!cm->mismatch_latched && !cm->silence_latched) {
        return false;
    }
    cm->mismatch_latched = false;
    cm->silence_latched = false;
    cm->conflict = false;
    return true;
}