/* PressGuard 4 ms scan (spec section 6, TODOs 2-8).
 *
 * pg_scan() composes supervision, inputs, two-hand, stroke, valve monitor and cross-monitor
 * into this channel's OUTPUT word, XSTATE PDU and HMI STATUS report (every 100 ms). Pure C,
 * time passed in; the Zephyr main feeds accepted telegrams and calls pg_scan every 4 ms.
 */
#ifndef PG_SCAN_H
#define PG_SCAN_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "crossmon.h"
#include "inputs.h"
#include "pg_codec.h"
#include "pressguard.h"
#include "stroke.h"
#include "supervision.h"
#include "twohand.h"
#include "valvemon.h"

struct pg_scan_out {
    uint8_t outputs;        /* this channel's OUTPUT bits */
    uint8_t state;          /* ch_status */
    uint16_t faults;        /* PG_FAULT_* */
    uint8_t last_comm_error;
    uint16_t comm_error_count;
    uint16_t strokes;
    bool send_output;       /* true on an 8 ms OUTPUT slot */
    bool send_xstate;       /* true on a 4 ms XSTATE slot */
    bool send_status;       /* true on a 100 ms STATUS slot */
    uint8_t xstate[PG_XSTATE_LEN];
    uint8_t status[PG_STATUS_LEN];
    uint8_t output_pdu[PG_OUTPUT_LEN];
};

struct pg_scan {
    bool ch_b;
    uint32_t now_ms;
    uint32_t next_xstate_ms;
    uint32_t next_output_ms;
    uint32_t next_status_ms;
    uint16_t out_seq;
    struct pg_sup sup;
    struct pg_inputs inputs;
    struct pg_twohand twohand;
    struct pg_stroke stroke;
    struct pg_valvemon valvemon;
    struct pg_crossmon crossmon;
    uint16_t last_inputs;
    uint8_t last_outputs;   /* OUTPUT word sent by the previous scan (valve command feedback) */
    bool reset_prev;
    bool booted;
    bool valve_armed;       /* the valve monitor has seen a closed spool (or a down command) */
};

void pg_scan_init(struct pg_scan *s, bool ch_b, uint32_t now_ms);

/* Feed one received INPUT PDU (FC or IO connection id is chosen by ch_b) at now_ms. Returns
 * the supervision result (valid / error class). */
struct pg_sup_result pg_scan_input(struct pg_scan *s, const uint8_t *pdu, size_t len,
                                   uint32_t now_ms);

/* Feed one received XSTATE PDU from the partner at now_ms. */
bool pg_scan_xstate(struct pg_scan *s, const uint8_t *pdu, size_t len, uint32_t now_ms);

/* Run one scan at now_ms. */
void pg_scan(struct pg_scan *s, uint32_t now_ms, struct pg_scan_out *out);

#endif