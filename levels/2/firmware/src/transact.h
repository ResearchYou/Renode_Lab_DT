#ifndef TRANSACT_H
#define TRANSACT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define MB_UNITS_MAX 6u /* units 1..5 are used */

enum tx_result {
    TX_OK = 0,
    TX_EXCEPTION, /* the device answered with an exception code */
    TX_TIMEOUT,   /* no reply at all */
    TX_CRC,       /* a reply came with a bad CRC */
    TX_BAD_FRAME, /* a reply came that is not this unit's answer to this request */
    TX_BAD_ARGS,  /* unit out of range */
};

/* Counters of each unit, printed nowhere and judged by nobody: for your own debugging. */
struct tx_stats {
    uint32_t ok;
    uint32_t timeout;
    uint32_t crc;
    uint32_t exception;
    uint32_t retries;
    bool online;
};

void tx_init(void);

/* Sends the request and takes its reply into resp. `valid` (optional) returns false for a reply
 * that parses but is wrong for the caller (an absurd value); it is retried like a bad CRC. */
enum tx_result mb_transact(uint8_t unit, const uint8_t *req, size_t req_len, uint8_t *resp, size_t resp_max,
                           size_t *resp_len, uint8_t *exception, bool (*valid)(const uint8_t *resp, size_t len,
                                                                            void *ctx), void *ctx, bool busy);

const struct tx_stats *tx_stats_of(uint8_t unit);

#endif
