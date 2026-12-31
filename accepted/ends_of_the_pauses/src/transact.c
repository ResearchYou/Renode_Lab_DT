#include "transact.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "modbus.h"
#include "sched.h"

/* A healthy device answers within 20 ms and its longest answer frame is 11 bytes (6.3 ms). */
#define REPLY_WAIT_US 60000u
/* Request start to next request start: the statement allows 50..200 ms. */
#define RETRY_GAP_US 190000u
#define REQUEST_MAX 3u
/* Time from the busy answer to the repeated request: the statement asks 50 ms or more. */
#define BUSY_GAP_US 50000u

static struct tx_stats stats[MB_UNITS_MAX];

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void wait_until(uint64_t when_us)
{
    uint64_t now = now_us();

    if (when_us > now) {
        k_usleep((int32_t)(when_us - now));
    }
}

void tx_init(void)
{
    memset(stats, 0, sizeof(stats));
    for (uint8_t unit = 1u; unit < MB_UNITS_MAX; unit++) {
        stats[unit].online = true;
    }
}

/* One request and its answer, retries, the busy answer (problem.md, "Your task: the transaction"). */
enum tx_result mb_transact(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                           size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *, size_t, void *),
                           void *ctx, bool busy)
{
    uint8_t requests = 0u;

    *resp_len = 0u;
    *exception = 0u;
    if (unit == 0u || unit >= MB_UNITS_MAX || req_len < 2u) {
        return TX_BAD_ARGS;
    }
    for (;;) {
        bool broken = false;
        uint8_t byte_count = 0u;
        uint8_t exc = 0u;
        enum mb_parse parse;
        enum tx_result failed;
        uint64_t sent_at;
        size_t got;

        bus_flush();
        sent_at = bus_send(req, req_len);
        sched_sent(unit);
        got = bus_read_frame(resp, resp_max, REPLY_WAIT_US, &broken);
        if (got == 0u) {
            parse = MB_PARSE_TOO_SHORT;
        } else {
            parse = mb_parse_response(unit, req[1], resp, got, &byte_count, &exc);
        }

        if (got > 0u && parse == MB_PARSE_EXCEPTION) {
            *exception = exc;
            sched_online_again(unit);
            stats[unit].exception++;
            if (exc == MB_EX_BUSY && busy) {
                stats[unit].retries++;
                k_usleep(BUSY_GAP_US);
                continue;
            }
            return TX_EXCEPTION;
        }

        if (got > 0u && parse == MB_PARSE_OK && (valid == NULL || valid(resp, got, ctx))) {
            *resp_len = got;
            stats[unit].ok++;
            stats[unit].online = true;
            sched_online_again(unit);
            return TX_OK;
        }

        if (got == 0u) {
            failed = TX_TIMEOUT;
        } else if (parse == MB_PARSE_CRC) {
            failed = TX_CRC;
        } else {
            failed = TX_BAD_FRAME;
        }

        requests++;
        stats[unit].retries++;
        if (requests >= REQUEST_MAX) {
            if (failed == TX_TIMEOUT) {
                stats[unit].timeout++;
            } else if (failed == TX_CRC) {
                stats[unit].crc++;
            }
            stats[unit].online = false;
            sched_offline(unit);
            return failed;
        }
        wait_until(sent_at + RETRY_GAP_US);
    }
}

const struct tx_stats *tx_stats_of(uint8_t unit)
{
    return unit < MB_UNITS_MAX ? &stats[unit] : NULL;
}