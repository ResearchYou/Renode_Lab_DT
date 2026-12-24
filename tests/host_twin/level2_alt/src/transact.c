#include "transact.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "modbus.h"
#include "sched.h"

#define REPLY_WAIT_US 60000u /* devices answer in 5..20 ms */
#define PAUSE_US 60000u
#define ATTEMPTS 3u
#define BUSY_ATTEMPTS 5u

static struct tx_stats stats[MB_UNITS_MAX];

void tx_init(void)
{
    memset(stats, 0, sizeof(stats));
    for (uint8_t unit = 1u; unit < MB_UNITS_MAX; unit++) {
        stats[unit].online = true;
    }
}

/* One request and its answer. */
static enum tx_result ask_once(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                               size_t *resp_len, uint8_t *exception,
                               bool (*valid)(const uint8_t *, size_t, void *), void *ctx)
{
    bool broken = false;
    uint8_t count = 0u;
    size_t got;

    bus_flush();
    bus_send(req, req_len);
    sched_sent(unit);
    got = bus_read_frame(resp, resp_max, REPLY_WAIT_US, &broken);
    if (got == 0u) {
        stats[unit].timeout++;
        return TX_TIMEOUT;
    }
    switch (mb_parse_response(unit, req[1], resp, got, &count, exception)) {
    case MB_PARSE_OK:
        break;
    case MB_PARSE_EXCEPTION:
        stats[unit].exception++;
        *resp_len = got;
        return TX_EXCEPTION;
    case MB_PARSE_CRC:
        stats[unit].crc++;
        return TX_CRC;
    default:
        return TX_BAD_FRAME;
    }
    if (valid != NULL && !valid(resp, got, ctx)) {
        return TX_BAD_FRAME;
    }
    *resp_len = got;
    return TX_OK;
}

enum tx_result mb_transact(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                           size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *, size_t, void *),
                           void *ctx, bool busy)
{
    enum tx_result result = TX_BAD_ARGS;
    unsigned lost = 0u;
    unsigned refused = 0u;

    *resp_len = 0u;
    *exception = 0u;
    if (unit == 0u || unit >= MB_UNITS_MAX) {
        return TX_BAD_ARGS;
    }
    while (lost < ATTEMPTS && refused < BUSY_ATTEMPTS) {
        if (lost + refused > 0u) {
            stats[unit].retries++;
            k_usleep(PAUSE_US);
        }
        result = ask_once(unit, req, req_len, resp, resp_max, resp_len, exception, valid, ctx);
        if (result == TX_OK || result == TX_EXCEPTION) {
            stats[unit].online = true; /* an exception is an answer */
            sched_online_again(unit);
            if (result == TX_OK || !busy || *exception != MB_EX_BUSY) {
                return result;
            }
            refused++;
        } else {
            lost++;
        }
    }
    if (lost == ATTEMPTS) {
        stats[unit].online = false;
        sched_offline(unit);
    }
    return result;
}

const struct tx_stats *tx_stats_of(uint8_t unit)
{
    return unit < MB_UNITS_MAX ? &stats[unit] : NULL;
}
