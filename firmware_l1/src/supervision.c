#include "supervision.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

static void record_error(struct pg_sup *s, uint8_t kind)
{
    if (kind <= PG_ERR_TIMEOUT) {
        s->errors[kind]++;
    }
    s->last_error = kind;
    s->error_count++;
    s->synced = false;
    s->seen_valid = false;
    s->valid_run = 0;
    s->passivated = true;
}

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
    struct pg_sup_result r;

    if (len != PG_INPUT_LEN && len != PG_OUTPUT_LEN && len != PG_XSTATE_LEN &&
        len != PG_STATUS_LEN) {
        return pg_sup_feed_classified(s, PG_CLASS_CRC, now_ms);
    }
    bool crc_ok = pg_crc32_conn(s->conn_id, pdu, len - 4u) ==
                  ((uint32_t)pdu[len - 4u] | ((uint32_t)pdu[len - 3u] << 8) |
                   ((uint32_t)pdu[len - 2u] << 16) | ((uint32_t)pdu[len - 1u] << 24));

    if (!crc_ok) {
        return pg_sup_feed_classified(s, PG_CLASS_CRC, now_ms);
    }
    uint16_t seq = (uint16_t)(pdu[0] | ((uint16_t)pdu[1] << 8));

    if (s->synced && seq != s->expect) {
        return pg_sup_feed_classified(s, PG_CLASS_SEQUENCE, now_ms);
    }
    s->expect = seq;
    r = pg_sup_feed_classified(s, PG_CLASS_OK, now_ms);
    return r;
}

struct pg_sup_result pg_sup_feed_classified(struct pg_sup *s, enum pg_class cls, uint32_t now_ms)
{
    struct pg_sup_result r = {cls, false, false, PG_ERR_NONE};

    if (cls == PG_CLASS_CRC) {
        record_error(s, PG_ERR_CRC);
        r.passivated = true;
        r.error = PG_ERR_CRC;
        return r;
    }
    if (cls == PG_CLASS_SEQUENCE) {
        record_error(s, PG_ERR_SEQUENCE);
        r.passivated = true;
        r.error = PG_ERR_SEQUENCE;
        return r;
    }
    s->synced = true;
    s->seen_valid = true;
    s->expect = (uint16_t)(s->expect + 1u);
    s->last_valid_ms = now_ms;
    s->timed_out = false;
    if (s->valid_run < PG_VALVE_RUN) {
        s->valid_run++;
    }
    r.valid = true;
    return r;
}

bool pg_sup_poll_timeout(struct pg_sup *s, uint32_t now_ms)
{
    if (s->timed_out) {
        return false;
    }
    int32_t since = (int32_t)(now_ms - s->last_valid_ms);

    if (since < (int32_t)PG_WATCHDOG_MS) {
        return false;
    }
    s->timed_out = true;
    record_error(s, PG_ERR_TIMEOUT);
    s->passivated = true;
    return true;
}

bool pg_sup_ok(const struct pg_sup *s)
{
    return s->synced && !s->timed_out && s->valid_run >= PG_VALVE_RUN;
}

bool pg_sup_passivated(const struct pg_sup *s)
{
    return s->passivated;
}

bool pg_sup_reset_edge(struct pg_sup *s, bool reset_now, bool reset_prev)
{
    if (!reset_prev || reset_now) {
        return false;
    }
    if (!s->passivated) {
        return false;
    }
    if (!s->seen_valid || s->valid_run < PG_VALVE_RUN) {
        return false;
    }
    s->passivated = false;
    return true;
}

void pg_sup_passivate(struct pg_sup *s)
{
    s->passivated = true;
}
