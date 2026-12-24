#include "transact.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "modbus.h"
#include "sched.h"

#define REPLY_WAIT_US 100000u

static struct tx_stats stats[MB_UNITS_MAX];

void tx_init(void)
{
    memset(stats, 0, sizeof(stats));
    for (uint8_t unit = 1u; unit < MB_UNITS_MAX; unit++) {
        stats[unit].online = true;
    }
}

/* TODO 1 (problem.md, "The transaction"): retries, the busy answer, offline and online.
 * This stub asks once, takes any answer that parses, and never declares a unit offline. */
enum tx_result mb_transact(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                           size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *, size_t, void *),
                           void *ctx, bool busy)
{
    bool broken = false;
    uint8_t count = 0u;
    size_t got;

    ARG_UNUSED(valid);
    ARG_UNUSED(ctx);
    ARG_UNUSED(busy);
    *resp_len = 0u;
    *exception = 0u;
    if (unit == 0u || unit >= MB_UNITS_MAX) {
        return TX_BAD_ARGS;
    }
    bus_flush();
    bus_send(req, req_len);
    sched_sent(unit);
    got = bus_read_frame(resp, resp_max, REPLY_WAIT_US, &broken);
    if (got == 0u) {
        return TX_TIMEOUT;
    }
    if (mb_parse_response(unit, req[1], resp, got, &count, exception) != MB_PARSE_OK) {
        return TX_BAD_FRAME;
    }
    *resp_len = got;
    stats[unit].ok++;
    return TX_OK;
}

const struct tx_stats *tx_stats_of(uint8_t unit)
{
    return unit < MB_UNITS_MAX ? &stats[unit] : NULL;
}
