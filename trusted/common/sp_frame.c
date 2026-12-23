#include "sp_frame.h"

#include <string.h>

#include "sp_crc32.h"

static void put_le16(uint8_t *out, uint16_t v)
{
    out[0] = (uint8_t)v;
    out[1] = (uint8_t)(v >> 8);
}

static void put_le32(uint8_t *out, uint32_t v)
{
    out[0] = (uint8_t)v;
    out[1] = (uint8_t)(v >> 8);
    out[2] = (uint8_t)(v >> 16);
    out[3] = (uint8_t)(v >> 24);
}

static uint16_t get_le16(const uint8_t *in)
{
    return (uint16_t)((uint16_t)in[0] | ((uint16_t)in[1] << 8));
}

static uint32_t get_le32(const uint8_t *in)
{
    return (uint32_t)in[0] | ((uint32_t)in[1] << 8) | ((uint32_t)in[2] << 16) |
           ((uint32_t)in[3] << 24);
}

size_t sp_frame_build(uint8_t dst, uint8_t src, uint8_t type, uint8_t seq, const uint8_t *payload,
                      size_t len, uint8_t *out, size_t cap)
{
    size_t total = len + SP_OVERHEAD;

    if (len > SP_MAX_PAYLOAD || cap < total) {
        return 0;
    }
    out[0] = SP_SYNC;
    out[1] = dst;
    out[2] = src;
    out[3] = type;
    out[4] = seq;
    put_le16(&out[5], (uint16_t)len);
    if (len > 0u) {
        memcpy(&out[SP_HEADER_LEN], payload, len);
    }
    /* The CRC covers dst, src, type, seq, len and the payload, little-endian. */
    put_le32(&out[SP_HEADER_LEN + len], sp_crc32(&out[1], len + SP_HEADER_LEN - 1u));
    return total;
}

void sp_parser_init(struct sp_parser *p)
{
    p->have = 0;
    p->consumed = 0;
    p->crc_errors = 0;
    p->len_errors = 0;
    p->sync_skips = 0;
}

/* Drop leading bytes that are not the sync byte; each dropped byte is a sync skip. */
static void resync(struct sp_parser *p)
{
    size_t drop = 0;

    while (drop < p->have && p->buf[drop] != SP_SYNC) {
        drop++;
    }
    p->sync_skips += (uint32_t)drop;
    p->have -= drop;
    memmove(&p->buf[0], &p->buf[drop], p->have);
}

int sp_parser_feed(struct sp_parser *p, uint8_t byte, struct sp_frame *frame)
{
    if (p->consumed > 0u) {
        /* The caller is done with the last payload: its bytes leave, and so does any junk
         * before the next sync byte. */
        p->have -= p->consumed;
        memmove(&p->buf[0], &p->buf[p->consumed], p->have);
        p->consumed = 0;
        resync(p);
    }
    if (p->have == 0u) {
        if (byte != SP_SYNC) {
            p->sync_skips++;
            return 0;
        }
        p->buf[p->have++] = byte;
        return 0;
    }
    p->buf[p->have++] = byte;
    for (;;) {
        size_t n;

        if (p->have < SP_HEADER_LEN) {
            return 0;
        }
        n = (size_t)p->buf[5] | ((size_t)p->buf[6] << 8);
        if (n > SP_MAX_PAYLOAD) {
            p->len_errors++;
            p->have--;
            memmove(&p->buf[0], &p->buf[1], p->have);
            resync(p);
            if (p->have == 0u) {
                return 0;
            }
            continue;
        }
        if (p->have < n + SP_OVERHEAD) {
            return 0;
        }
        if (sp_crc32(&p->buf[1], n + SP_HEADER_LEN - 1u) == get_le32(&p->buf[SP_HEADER_LEN + n])) {
            frame->dst = p->buf[1];
            frame->src = p->buf[2];
            frame->type = p->buf[3];
            frame->seq = p->buf[4];
            frame->payload = &p->buf[SP_HEADER_LEN];
            frame->len = n;
            p->consumed = n + SP_OVERHEAD;
            return 1;
        }
        p->crc_errors++;
        p->have--;
        memmove(&p->buf[0], &p->buf[1], p->have);
        resync(p);
        if (p->have == 0u) {
            return 0;
        }
    }
}

size_t sp_hello_pack(const struct sp_hello *m, uint8_t *out)
{
    put_le16(&out[0], m->version);
    out[2] = m->slot;
    out[3] = m->reset_reason;
    put_le16(&out[4], m->boot_count);
    put_le32(&out[6], m->security_counter);
    return SP_HELLO_LEN;
}

int sp_hello_unpack(const uint8_t *in, size_t len, struct sp_hello *m)
{
    if (len != SP_HELLO_LEN) {
        return -1;
    }
    m->version = get_le16(&in[0]);
    m->slot = in[2];
    m->reset_reason = in[3];
    m->boot_count = get_le16(&in[4]);
    m->security_counter = get_le32(&in[6]);
    return 0;
}

size_t sp_offer_pack(const struct sp_offer *m, uint8_t *out)
{
    put_le16(&out[0], m->version);
    put_le32(&out[2], m->security_counter);
    put_le32(&out[6], m->size);
    out[10] = m->slot;
    out[11] = m->image_id;
    return SP_OFFER_LEN;
}

int sp_offer_unpack(const uint8_t *in, size_t len, struct sp_offer *m)
{
    if (len != SP_OFFER_LEN) {
        return -1;
    }
    m->version = get_le16(&in[0]);
    m->security_counter = get_le32(&in[2]);
    m->size = get_le32(&in[6]);
    m->slot = in[10];
    m->image_id = in[11];
    return 0;
}

size_t sp_get_pack(const struct sp_get *m, uint8_t *out)
{
    out[0] = m->image_id;
    put_le32(&out[1], m->offset);
    put_le16(&out[5], m->max_bytes);
    return SP_GET_LEN;
}

int sp_get_unpack(const uint8_t *in, size_t len, struct sp_get *m)
{
    if (len != SP_GET_LEN) {
        return -1;
    }
    m->image_id = in[0];
    m->offset = get_le32(&in[1]);
    m->max_bytes = get_le16(&in[5]);
    return 0;
}

size_t sp_data_pack(uint8_t image_id, uint32_t offset, const uint8_t *data, size_t data_len,
                    uint8_t *out)
{
    if (data_len > SP_MAX_DATA) {
        return 0;
    }
    out[0] = image_id;
    put_le32(&out[1], offset);
    if (data_len > 0u) {
        memcpy(&out[SP_DATA_HDR_LEN], data, data_len);
    }
    return SP_DATA_HDR_LEN + data_len;
}

int sp_data_unpack(const uint8_t *in, size_t len, uint8_t *image_id, uint32_t *offset,
                   const uint8_t **data)
{
    if (len < SP_DATA_HDR_LEN || len > SP_DATA_MAX_LEN) {
        return -1;
    }
    *image_id = in[0];
    *offset = get_le32(&in[1]);
    *data = &in[SP_DATA_HDR_LEN];
    return (int)(len - SP_DATA_HDR_LEN);
}

size_t sp_result_pack(const struct sp_result *m, uint8_t *out)
{
    out[0] = m->image_id;
    out[1] = m->code;
    return SP_RESULT_LEN;
}

int sp_result_unpack(const uint8_t *in, size_t len, struct sp_result *m)
{
    if (len != SP_RESULT_LEN) {
        return -1;
    }
    m->image_id = in[0];
    m->code = in[1];
    return 0;
}

size_t sp_confirmed_pack(const struct sp_confirmed *m, uint8_t *out)
{
    put_le16(&out[0], m->version);
    out[2] = m->slot;
    out[3] = m->image_id;
    return SP_CONFIRMED_LEN;
}

int sp_confirmed_unpack(const uint8_t *in, size_t len, struct sp_confirmed *m)
{
    if (len != SP_CONFIRMED_LEN) {
        return -1;
    }
    m->version = get_le16(&in[0]);
    m->slot = in[2];
    m->image_id = in[3];
    return 0;
}

int sp_payload_len_ok(uint8_t type, size_t len)
{
    switch (type) {
    case SP_T_HELLO:
        return len == SP_HELLO_LEN;
    case SP_T_OFFER:
        return len == SP_OFFER_LEN;
    case SP_T_GET:
        return len == SP_GET_LEN;
    case SP_T_DATA:
        return len >= SP_DATA_HDR_LEN && len <= SP_DATA_MAX_LEN;
    case SP_T_RESULT:
        return len == SP_RESULT_LEN;
    case SP_T_CONFIRMED:
        return len == SP_CONFIRMED_LEN;
    case SP_T_STATUS:
        return len == SP_STATUS_LEN;
    default:
        return 0;
    }
}