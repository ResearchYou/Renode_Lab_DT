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

static uint64_t backoff(unsigned attempt)
{
    /* Same delay after each failed attempt: the reply wait (TRANSACT_TIMEOUT_US) follows, so
     * the spacing between two requests of one transaction stays 150 ms, inside the 50..200 ms
     * retry window whatever the attempt. */
    ARG_UNUSED(attempt);
    return TRANSACT_BACKOFF_US;
}

/* Sends once and takes the reply. TX_CRC, TX_BAD_FRAME and TX_TIMEOUT are what a retry is for,
 * a busy exception is retried inside this when `busy` asks for it. The return of a write is
 * what the device says of the write itself: an exception means it did not apply it. */
static enum tx_result attempt(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                              size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *, size_t, void *),
                              void *ctx, bool busy)
{
    for (;;) {
        uint8_t frame[BUS_FRAME_MAX];
        bool broken = false;
        uint8_t count = 0u;
        size_t got;

        bus_flush();
        bus_send(req, req_len);
        sched_sent(unit);
        got = bus_read_frame(frame, sizeof(frame), TRANSACT_TIMEOUT_US, &broken);
        if (got == 0u) {
            return TX_TIMEOUT;
        }
        enum mb_parse parsed = mb_parse_response(unit, req[1], frame, got, &count, exception);

        if (parsed == MB_PARSE_EXCEPTION) {
            memcpy(resp, frame, got);
            *resp_len = got;
            if (!busy || *exception != MB_EX_BUSY) {
                stats[unit].exception++;
                return TX_EXCEPTION;
            }
            /* Not the unit's loss: asked again after a fixed delay, no attempt used, no
             * offline. The transaction layer writes the safe value again after it. */
            stats[unit].exception++;
            stats[unit].retries++;
            printk("PLC t=%llu unit=%u EXC 06\n", (unsigned long long)sched_now_us(), unit);
            k_usleep(TRANSACT_BACKOFF_US);
            continue;
        }
        if (parsed == MB_PARSE_CRC) {
            return TX_CRC;
        }
        if (parsed != MB_PARSE_OK || (valid != NULL && !valid(frame, got, ctx))) {
            return TX_BAD_FRAME;
        }
        memcpy(resp, frame, got);
        *resp_len = got;
        return TX_OK;
    }
}

enum tx_result mb_transact(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                           size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *, size_t, void *),
                           void *ctx, bool busy)
{
    enum tx_result result = TX_BAD_ARGS;

    *resp_len = 0u;
    *exception = 0u;
    if (unit == 0u || unit >= MB_UNITS_MAX) {
        return result;
    }
    for (unsigned attempt_no = 0u; attempt_no < TRANSACT_ATTEMPTS; attempt_no++) {
        if (attempt_no > 0u) {
            stats[unit].retries++;
            k_usleep(backoff(attempt_no - 1u));
        }
        result = attempt(unit, req, req_len, resp, resp_max, resp_len, exception, valid, ctx, busy);
        if (result == TX_OK) {
            stats[unit].ok++;
            stats[unit].online = true;
            sched_online_again(unit);
            return TX_OK;
        }
        if (result == TX_CRC) {
            stats[unit].crc++;
        } else if (result != TX_EXCEPTION) {
            stats[unit].timeout++;
        }
        printk("PLC t=%llu unit=%u %s\n", (unsigned long long)sched_now_us(), unit,
               result == TX_EXCEPTION ? "EXC" : result == TX_CRC ? "CRC" : "TIMEOUT");
    }
    stats[unit].online = false;
    sched_offline(unit);
    if (result == TX_EXCEPTION && (unit == 1u || unit == 2u)) {
        /* the device refused a write: write the fixed safe value again shortly */
        sched_repeat(unit);
    }
    return result;
}

const struct tx_stats *tx_stats_of(uint8_t unit)
{
    return unit < MB_UNITS_MAX ? &stats[unit] : NULL;
}
