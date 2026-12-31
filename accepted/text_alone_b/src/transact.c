#include "transact.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "modbus.h"
#include "sched.h"

/* Replies arrive within 20 ms plus the longest answer frame (6.3 ms). */
#define REPLY_TIMEOUT_US 50000u
/* Fixed pause after a failed request before repeating it. */
#define FAILED_PAUSE_US 60000u
#define BUSY_PAUSE_US 75000u
#define FAILED_LIMIT 3u

static struct tx_stats stats[MB_UNITS_MAX];

enum exchange {
    EX_OK,
    EX_EXCEPTION,
    EX_NO_FRAME,
    EX_BAD_CRC,
    EX_OTHER_BAD,
};

static enum exchange exchange_once(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                                   size_t *got_out, bool (*valid)(const uint8_t *, size_t, void *), void *ctx,
                                   uint8_t *exception_out)
{
    bool broken = false;
    uint8_t byte_count = 0u;
    uint8_t exc = 0u;
    size_t got;
    enum mb_parse parse;

    *got_out = 0u;
    *exception_out = 0u;
    bus_flush();
    bus_send(req, req_len);
    sched_sent(unit);
    got = bus_read_frame(resp, resp_max, REPLY_TIMEOUT_US, &broken);
    if (got == 0u) {
        return EX_NO_FRAME;
    }
    parse = mb_parse_response(unit, req[1], resp, got, &byte_count, &exc);
    if (parse == MB_PARSE_EXCEPTION) {
        *exception_out = exc;
        *got_out = got;
        return EX_EXCEPTION;
    }
    if (parse == MB_PARSE_CRC) {
        return EX_BAD_CRC;
    }
    if (parse != MB_PARSE_OK) {
        return EX_OTHER_BAD;
    }
    if (valid != NULL && !valid(resp, got, ctx)) {
        return EX_OTHER_BAD;
    }
    *got_out = got;
    return EX_OK;
}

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
    unsigned failed = 0u;

    *resp_len = 0u;
    *exception = 0u;
    if (unit == 0u || unit >= MB_UNITS_MAX || req_len < 2u) {
        return TX_BAD_ARGS;
    }

    for (;;) {
        size_t got = 0u;
        uint8_t exc = 0u;
        enum exchange ex = exchange_once(unit, req, req_len, resp, resp_max, &got, valid, ctx, &exc);

        if (ex == EX_EXCEPTION) {
            *exception = exc;
            stats[unit].exception++;
            sched_online_again(unit);
            if (exc == MB_EX_BUSY && busy) {
                stats[unit].retries++;
                k_usleep(BUSY_PAUSE_US);
                continue;
            }
            return TX_EXCEPTION;
        }
        if (ex == EX_OK) {
            *resp_len = got;
            stats[unit].ok++;
            stats[unit].online = true;
            sched_online_again(unit);
            return TX_OK;
        }

        failed++;
        stats[unit].retries++;
        if (failed < FAILED_LIMIT) {
            k_usleep(FAILED_PAUSE_US);
            continue;
        }
        stats[unit].online = false;
        if (ex == EX_NO_FRAME) {
            stats[unit].timeout++;
            sched_offline(unit);
            return TX_TIMEOUT;
        }
        if (ex == EX_BAD_CRC) {
            stats[unit].crc++;
            sched_offline(unit);
            return TX_CRC;
        }
        sched_offline(unit);
        return TX_BAD_FRAME;
    }
}

const struct tx_stats *tx_stats_of(uint8_t unit)
{
    return unit < MB_UNITS_MAX ? &stats[unit] : NULL;
}