#include "pg_frame.h"

#include <stdbool.h>
#include <string.h>

#define HEADER_LEN 5u /* sync + dst + src + type + len */
#define BODY_AT_LEAST (HEADER_LEN + 1u) /* buf[4], the length, is read at once */

void pg_put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

void pg_put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

uint16_t pg_get16(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

uint32_t pg_get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

size_t pg_type_len(uint8_t type)
{
    switch (type) {
    case PG_TYPE_INPUT:
        return PG_INPUT_LEN;
    case PG_TYPE_OUTPUT:
        return PG_OUTPUT_LEN;
    case PG_TYPE_XSTATE:
        return PG_XSTATE_LEN;
    case PG_TYPE_STATUS:
        return PG_STATUS_LEN;
    case PG_TYPE_HMI:
        return PG_HMI_LEN;
    default:
        return 0u;
    }
}

uint16_t pg_crc16(const uint8_t *buf, size_t len)
{
    uint16_t crc = PG_CRC_INIT;

    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)buf[i] << 8;
        for (int bit = 0; bit < 8; bit++) {
            bool top = (crc & 0x8000u) != 0u;

            crc = (uint16_t)(crc << 1);
            if (top) {
                crc = (uint16_t)(crc ^ PG_POLY);
            }
        }
    }
    return crc;
}

size_t pg_frame_build(uint8_t dst, uint8_t src, uint8_t type, const uint8_t *payload, size_t len,
                      uint8_t *out)
{
    size_t pos = 0;

    out[pos++] = PG_SYNC;
    out[pos++] = dst;
    out[pos++] = src;
    out[pos++] = type;
    out[pos++] = (uint8_t)len;
    if (len > 0u) {
        memcpy(&out[pos], payload, len);
    }
    pos += len;
    /* dst through the payload: everything but the sync byte. High byte first. */
    uint16_t crc = pg_crc16(&out[1], pos - 1u);

    out[pos++] = (uint8_t)(crc >> 8);
    out[pos++] = (uint8_t)crc;
    return pos;
}

void pg_parser_init(struct pg_parser *p)
{
    p->have = 0;
    p->consumed = 0;
    p->crc_errors = 0;
    p->len_errors = 0;
    p->sync_skips = 0;
    p->frames = 0;
}

/* Drop every leading byte that is not a sync byte; each dropped byte is a sync skip. */
static void drop_to_sync(struct pg_parser *p)
{
    size_t drop = 0;

    while (drop < p->have && p->buf[drop] != PG_SYNC) {
        drop++;
    }
    p->sync_skips += (uint32_t)drop;
    p->have -= drop;
    memmove(&p->buf[0], &p->buf[drop], p->have);
}

/* Drops the sync byte of a frame that failed, then the junk up to the next sync byte, so a bad
 * frame cannot swallow the good one behind it. */
static void drop_frame_start(struct pg_parser *p)
{
    p->have--;
    memmove(&p->buf[0], &p->buf[1], p->have);
    drop_to_sync(p);
}

int pg_parser_feed(struct pg_parser *p, uint8_t byte, struct pg_frame *f)
{
    size_t n;

    if (p->consumed > 0u) {
        memmove(&p->buf[0], &p->buf[p->consumed], p->have - p->consumed);
        p->have -= p->consumed;
        p->consumed = 0;
        drop_to_sync(p);
    }
    if (p->have == 0u) {
        /* Idle: wait for a sync byte and count the line noise. */
        if (byte != PG_SYNC) {
            p->sync_skips++;
            return 0;
        }
        p->buf[p->have++] = byte;
        return 0;
    }
    p->buf[p->have++] = byte;
    for (;;) {
        if (p->have < BODY_AT_LEAST) {
            return 0;
        }
        n = (size_t)p->buf[4];
        size_t want = pg_type_len(p->buf[3]);

        if (n > PG_MAX_PAYLOAD || (want != 0u && n != want)) {
            /* A length that cannot be right: rescan from the next sync byte, even inside these. */
            p->len_errors++;
            drop_frame_start(p);
            continue;
        }
        if (p->have < n + PG_OVERHEAD) {
            return 0;
        }
        /* dst..payload is n + 4 bytes from buf[1] on (dst, src, type, len and n payload bytes),
         * exactly the span pg_frame_build hashed; the two CRC bytes follow at n + 4 and n + 5. */
        const uint8_t *bp = &p->buf[1];
        uint16_t got = (uint16_t)((uint16_t)bp[n + 4u] << 8);

        got = (uint16_t)(got | bp[n + 5u]);
        if (pg_crc16(bp, n + 4u) == got) {
            f->dst = p->buf[1];
            f->src = p->buf[2];
            f->type = p->buf[3];
            f->payload = &p->buf[HEADER_LEN];
            f->payload_len = n;
            p->consumed = n + PG_OVERHEAD;
            p->frames++;
            return 1;
        }
        p->crc_errors++;
        drop_frame_start(p);
    }
}
