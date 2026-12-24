/* PressGuard connection supervision (spec section 3 and 6, TODO 2).
 *
 * One receiver per input connection (IO -> A, IO -> B, and optionally a crosslink partner).
 * Unsynced after boot, after any error and after reset: the next good-CRC telegram sets the
 * expected seq and is valid. A last valid telegram 30 ms old is a `timeout`. Any error
 * passivates the connection. It reintegrates only on a falling edge of RESET
 * (pg_sup_reset_edge) that comes after PG_VALVE_RUN valid telegrams in a row; an earlier edge is
 * lost.
 */
#ifndef PG_SUPERVISION_H
#define PG_SUPERVISION_H

#include <stdbool.h>
#include <stdint.h>

#include "pg_codec.h"
#include "pressguard.h"

struct pg_sup {
    uint32_t conn_id;
    bool synced;
    bool seen_valid;    /* at least one valid telegram since the last error */
    bool timed_out;
    bool passivated;    /* an error happened and the matching reset edge is needed */
    uint16_t expect;
    uint32_t last_valid_ms;
    uint32_t valid_run;
    uint32_t errors[4]; /* indexed by PG_ERR_* */
    uint8_t last_error;
    uint16_t error_count;
};

struct pg_sup_result {
    enum pg_class cls;       /* PG_CLASS_OK when the telegram is valid */
    bool valid;              /* this telegram was valid */
    bool passivated;         /* the connection is now passivated by an error (valve off) */
    uint8_t error;           /* PG_ERR_* when this call caused an error, else PG_ERR_NONE */
};

void pg_sup_init(struct pg_sup *s, uint32_t conn_id, uint32_t now_ms);

/* Feed one PDU (INPUT, OUTPUT or XSTATE) of len bytes at now_ms. */
struct pg_sup_result pg_sup_feed(struct pg_sup *s, const uint8_t *pdu, size_t len,
                                 uint32_t now_ms);

/* Feed a good-CRC PDU whose CRC and sequence were already classified by pg_codec (returns the
 * result for the receiver's sequence expectation and validity). */
struct pg_sup_result pg_sup_feed_classified(struct pg_sup *s, enum pg_class cls, uint32_t now_ms);

/* Watchdog: true on the call that finds the last valid telegram PG_WATCHDOG_MS old or older. That
 * is one `timeout` error, which passivates; the same silence never counts twice. */
bool pg_sup_poll_timeout(struct pg_sup *s, uint32_t now_ms);

/* True when the valve may run: synced, not timed out, and PG_VALVE_RUN valid telegrams in a row
 * since the last error. */
bool pg_sup_ok(const struct pg_sup *s);

/* True when the connection is passivated (any error since the last reset edge). The valve may
 * run only when this is false and pg_sup_ok() is true. */
bool pg_sup_passivated(const struct pg_sup *s);

/* The RESET input changed at now_ms. A rising edge does nothing; a falling edge (reset released)
 * after PG_VALVE_RUN valid telegrams since the last error reintegrates a passivated connection.
 * Returns true when this edge reintegrated it. */
bool pg_sup_reset_edge(struct pg_sup *s, bool reset_now, bool reset_prev);

/* Force a passivation (the channel state machine saw a crosslink or safety fault). */
void pg_sup_passivate(struct pg_sup *s);

#endif