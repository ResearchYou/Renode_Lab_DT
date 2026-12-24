/* TODO 2 (supervision.c): Connection supervision.
 * Keep one receiver per connection with a watchdog and passivate the connection on any error.
 * Re-synchronise after errors and reintegrate only on the falling edge of RESET once enough
 * valid telegrams have arrived.
 */
#include "supervision.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

void pg_sup_init(struct pg_sup *s, uint32_t conn_id, uint32_t now_ms)
{
    memset(s, 0, sizeof(*s));
    s->conn_id = conn_id;
    s->last_valid_ms = now_ms;
    s->last_error = PG_ERR_NONE;
}

struct pg_sup_result pg_sup_feed(struct pg_sup *s, const uint8_t *pdu, size_t len,
                                 uint32_t now_ms)
{
    (void)s;
    (void)pdu;
    (void)len;
    (void)now_ms;
    struct pg_sup_result r = {PG_CLASS_OK, false, false, PG_ERR_NONE};
    return r;
}

struct pg_sup_result pg_sup_feed_classified(struct pg_sup *s, enum pg_class cls, uint32_t now_ms)
{
    (void)s;
    (void)cls;
    (void)now_ms;
    struct pg_sup_result r = {PG_CLASS_OK, false, false, PG_ERR_NONE};
    return r;
}

bool pg_sup_poll_timeout(struct pg_sup *s, uint32_t now_ms)
{
    (void)s;
    (void)now_ms;
    return false;
}

bool pg_sup_ok(const struct pg_sup *s)
{
    (void)s;
    return false;
}

bool pg_sup_passivated(const struct pg_sup *s)
{
    (void)s;
    return false;
}

bool pg_sup_reset_edge(struct pg_sup *s, bool reset_now, bool reset_prev)
{
    (void)s;
    (void)reset_now;
    (void)reset_prev;
    return false;
}

void pg_sup_passivate(struct pg_sup *s)
{
    (void)s;
}
