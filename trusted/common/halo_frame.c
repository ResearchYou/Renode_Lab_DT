#include "halo_frame.h"

#include <stdbool.h>
#include <string.h>

#define HEADER_LEN 4u /* sync + type + two length bytes */

uint16_t halo_crc16_update(uint16_t crc, uint8_t byte)
{
    crc ^= (uint16_t)byte << 8;
    for (int bit = 0; bit < 8; bit++) {
        bool top = (crc & 0x8000u) != 0u;

        crc = (uint16_t)(crc << 1);
        if (top) {
            crc = (uint16_t)(crc ^ HALO_POLY);
        }
    }
    return crc;
}

uint16_t halo_crc16(const uint8_t *buf, size_t len)
{
    uint16_t crc = HALO_CRC_INIT;

    for (size_t i = 0; i < len; i++) {
        crc = halo_crc16_update(crc, buf[i]);
    }
    return crc;
}

size_t halo_frame_build(uint8_t type, const uint8_t *payload, size_t len, uint8_t *out, size_t cap)
{
    size_t total = len + HALO_OVERHEAD;

    if (len > HALO_MAX_PAYLOAD || cap < total) {
        return 0;
    }
    out[0] = HALO_SYNC;
    out[1] = type;
    out[2] = (uint8_t)len;
    out[3] = (uint8_t)(len >> 8);
    if (len > 0u) {
        memcpy(&out[HEADER_LEN], payload, len);
    }
    /* The CRC covers type, len and the payload (everything but the sync byte), high byte first. */
    uint16_t crc = halo_crc16(&out[1], len + 3u);

    out[HEADER_LEN + len] = (uint8_t)(crc >> 8);
    out[HEADER_LEN + len + 1u] = (uint8_t)crc;
    return total;
}

void halo_parser_init(struct halo_parser *p)
{
    p->have = 0;
    p->consumed = 0;
    p->crc_errors = 0;
    p->len_errors = 0;
    p->sync_skips = 0;
}

/* Drop every leading byte that is not 0xA5; each dropped byte is a sync skip. */
static void drop_to_sync(struct halo_parser *p)
{
    size_t drop = 0;

    while (drop < p->have && p->buf[drop] != HALO_SYNC) {
        drop++;
    }
    p->sync_skips += (uint32_t)drop;
    p->have -= drop;
    memmove(&p->buf[0], &p->buf[drop], p->have);
}

/* Drops the sync byte of a frame that failed, then the junk up to the next sync byte. */
static void drop_frame_start(struct halo_parser *p)
{
    p->have--;
    memmove(&p->buf[0], &p->buf[1], p->have);
    drop_to_sync(p);
}

int halo_parser_feed(struct halo_parser *p, uint8_t byte, uint8_t *type, const uint8_t **payload,
                     size_t *len)
{
    size_t n = 0;

    if (p->consumed > 0u) {
        /* The caller was done with the last payload (and with *payload, which the moves below
         * invalidate): its bytes leave, and so does any junk before the next sync byte. */
        memmove(&p->buf[0], &p->buf[p->consumed], p->have - p->consumed);
        p->have -= p->consumed;
        p->consumed = 0;
        drop_to_sync(p);
    }
    if (p->have == 0u) {
        /* Idle: wait for a sync byte, count the line noise. */
        if (byte != HALO_SYNC) {
            p->sync_skips++;
            return 0;
        }
        p->buf[p->have++] = byte;
        return 0;
    }
    p->buf[p->have++] = byte;
    for (;;) {
        if (p->have < HEADER_LEN) {
            return 0;
        }
        n = (size_t)p->buf[2] | ((size_t)p->buf[3] << 8);
        if (n > HALO_MAX_PAYLOAD) {
            /* Too long a length: rescan from the next 0xA5, even inside these bytes. */
            p->len_errors++;
            drop_frame_start(p);
            continue;
        }
        if (p->have < n + HALO_OVERHEAD) {
            return 0;
        }
        /* Full frame: the CRC is the last two bytes, high byte first, over type, len and the
         * payload. */
        if (halo_crc16(&p->buf[1], n + 3u) ==
            (uint16_t)(((uint16_t)p->buf[n + 4u] << 8) | p->buf[n + 5u])) {
            *type = p->buf[1];
            *payload = &p->buf[HEADER_LEN];
            *len = n;
            p->consumed = n + HALO_OVERHEAD;
            return 1;
        }
        /* A bad frame cannot swallow the one behind it: search the bytes after its 0xA5. */
        p->crc_errors++;
        drop_frame_start(p);
        continue;
    }
}