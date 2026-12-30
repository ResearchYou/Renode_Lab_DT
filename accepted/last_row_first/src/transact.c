#include "transact.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "modbus.h"
#include "sched.h"

static struct tx_stats stats[MB_UNITS_MAX];

void tx_init(void)
{
    memset(stats, 0, sizeof(stats));
    for (uint8_t unit = 1u; unit < MB_UNITS_MAX; unit++) {
        stats[unit].online = true;
    }
}

enum tx_result mb_transact(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                           size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *, size_t, void *),
                           void *ctx, bool busy)
{
    unsigned tries = 0u;
    enum tx_result last = TX_TIMEOUT;

    *resp_len = 0u;
    *exception = 0u;
    if (unit == 0u || unit >= MB_UNITS_MAX) {
        return TX_BAD_ARGS;
    }
    while (tries < 3u) {
        bool broken = false;
        uint8_t count = 0u;

        bus_flush();
        bus_send(req, req_len);
        sched_sent(unit);
        size_t got = bus_read_frame(resp, resp_max, 130000u, &broken);
        enum mb_parse p = got == 0u ? MB_PARSE_TOO_SHORT : mb_parse_response(unit, req[1], resp, got, &count, exception);

        if (got != 0u && p == MB_PARSE_OK && (valid == NULL || valid(resp, got, ctx))) {
            *resp_len = got;
            sched_online_again(unit);
            return TX_OK;
        }
        if (got != 0u && p == MB_PARSE_EXCEPTION) {
            if (busy && *exception == MB_EX_BUSY) {
                k_usleep(65000);
                continue;
            }
            *resp_len = got;
            return TX_EXCEPTION;
        }
        last = got == 0u ? TX_TIMEOUT : p == MB_PARSE_CRC ? TX_CRC : TX_BAD_FRAME;
        if (++tries < 3u) {
            k_usleep(65000);
        }
    }
    sched_offline(unit);
    return last;
}

const struct tx_stats *tx_stats_of(uint8_t unit)
{
    return unit < MB_UNITS_MAX ? &stats[unit] : NULL;
}
