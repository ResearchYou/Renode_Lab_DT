/* PressGuard cross-monitor (spec section 3 and 6, TODO 7; section 5 X1).
 *
 * XSTATE every 4 ms on the crosslink: connection PG_CONN_A_B for A -> B and PG_CONN_B_A for
 * B -> A. The partner's accepted inputs, state and valve decision are compared with this
 * channel's: a different valve decision (the VALVE_DOWN bit of the OUTPUT word) for more than
 * 20 ms, or no valid XSTATE for more than 20 ms, puts this channel in SAFE (valve off,
 * reset needed). Exactly 20 ms of conflict or silence is tolerated, 21 ms latches the fault. A
 * telegram with a wrong length, CRC or seq is ignored: it is no fault by itself.
 */
#ifndef PG_CROSSMON_H
#define PG_CROSSMON_H

#include <stdbool.h>
#include <stdint.h>

#include "pg_codec.h"
#include "pressguard.h"

#define PG_CROSS_LIMIT_MS 20u

struct pg_crossmon {
    bool ch_b;
    uint32_t tx_conn;
    uint32_t rx_conn;
    uint16_t seq;
    bool synced;
    uint16_t expect;
    bool seen_valid;
    uint32_t last_valid_ms;
    uint32_t silent_since_ms;
    bool partner_lost;       /* no valid XSTATE within 20 ms */
    bool partner_valve_down;
    uint16_t partner_inputs;
    uint8_t partner_state;
    uint8_t partner_outputs;
    uint16_t partner_faults;
    bool conflict;
    uint32_t conflict_since_ms;
    bool mismatch_latched;
    uint32_t mismatch_ms;
    bool silence_latched;
    uint32_t silence_ms;
};

void pg_crossmon_init(struct pg_crossmon *cm, bool ch_b, uint32_t now_ms);

/* Build this channel's XSTATE PDU into out (PG_XSTATE_LEN bytes) from the current inputs,
 * state, outputs and faults; seq increments per frame. */
void pg_crossmon_build(struct pg_crossmon *cm, uint16_t inputs, uint8_t state, uint8_t outputs,
                       uint16_t faults, uint8_t *out);

/* Feed a received XSTATE PDU (payload of a PG_TYPE_XSTATE frame) at now_ms. True when the
 * length and CRC-32 hold with the partner connection id and the seq is next. */
bool pg_crossmon_rx(struct pg_crossmon *cm, const uint8_t *pdu, size_t len, uint32_t now_ms);

/* Compare this channel's valve decision with the partner's last valid one at now_ms. Returns
 * false when no valid XSTATE arrived within 20 ms or a conflicting decision has lasted more
 * than 20 ms (the fault latches until the reset edge). */
bool pg_crossmon_compare(struct pg_crossmon *cm, bool self_valve_down, uint32_t now_ms);

/* True when the partner conflict or silence latched the fault; the scan puts the channel in
 * SAFE. */
bool pg_crossmon_fault(const struct pg_crossmon *cm);

/* True while the partner has no valid XSTATE within 20 ms. */
bool pg_crossmon_partner_lost(const struct pg_crossmon *cm);

/* The reset falling edge clears the latched faults. */
bool pg_crossmon_reset_edge(struct pg_crossmon *cm);

#endif