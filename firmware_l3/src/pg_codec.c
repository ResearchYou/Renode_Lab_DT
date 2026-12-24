#include "pg_codec.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BITS_PER_BYTE 8u

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint16_t get16(const uint8_t *p)
{
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

uint16_t pg_crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = PG_CRC16_INIT;

    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)((uint16_t)data[i] << 8);
        for (unsigned bit = 0; bit < BITS_PER_BYTE; bit++) {
            if ((crc & 0x8000u) != 0u) {
                crc = (uint16_t)((crc << 1) ^ PG_CRC16_POLY);
            } else {
                crc = (uint16_t)(crc << 1);
            }
        }
    }
    return crc;
}

static uint32_t crc32_raw(uint32_t crc, const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < BITS_PER_BYTE; bit++) {
            if ((crc & 1u) != 0u) {
                crc = (crc >> 1) ^ PG_CRC32_POLY;
            } else {
                crc >>= 1;
            }
        }
    }
    return crc;
}

uint32_t pg_crc32(const uint8_t *data, size_t len)
{
    return crc32_raw(PG_CRC32_INIT, data, len) ^ PG_CRC32_INIT;
}

uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len)
{
    uint8_t id[4];

    put32(id, conn_id);
    return crc32_raw(crc32_raw(PG_CRC32_INIT, id, sizeof(id)), data, len) ^ PG_CRC32_INIT;
}

size_t pg_frame_build(uint8_t dst, uint8_t src, uint8_t type, const uint8_t *payload, size_t len,
                      uint8_t *out)
{
    if (len > PG_MAX_PAYLOAD) {
        return 0;
    }
    out[0] = PG_SYNC;
    out[1] = dst;
    out[2] = src;
    out[3] = type;
    out[4] = (uint8_t)len;
    for (size_t i = 0; i < len; i++) {
        out[5 + i] = payload[i];
    }
    uint16_t crc = pg_crc16(&out[1], len + 4u);

    out[5 + len] = (uint8_t)(crc >> 8);
    out[6 + len] = (uint8_t)(crc & 0xFFu);
    return len + PG_OVERHEAD;
}

bool pg_frame_parse(const uint8_t *buf, size_t len, struct pg_rx_frame *f)
{
    if (len < PG_OVERHEAD || buf[0] != PG_SYNC) {
        return false;
    }
    size_t plen = buf[4];

    if (plen > PG_MAX_PAYLOAD || len != plen + PG_OVERHEAD) {
        return false;
    }
    uint16_t want = pg_crc16(&buf[1], plen + 4u);
    uint16_t got = (uint16_t)(((uint16_t)buf[5 + plen] << 8) | buf[6 + plen]);

    if (want != got) {
        return false;
    }
    f->dst = buf[1];
    f->src = buf[2];
    f->type = buf[3];
    f->payload = &buf[5];
    f->len = plen;
    return true;
}

static bool crc_of_pdu_ok(const uint8_t *buf, size_t len, uint32_t conn_id)
{
    if (len < 4u) {
        return false;
    }
    return pg_crc32_conn(conn_id, buf, len - 4u) == get32(&buf[len - 4u]);
}

void pg_input_build(const struct pg_input *pdu, uint32_t conn_id, uint8_t *out)
{
    put16(&out[0], pdu->seq);
    put16(&out[2], pdu->inputs);
    out[4] = pdu->io_status;
    put32(&out[5], pg_crc32_conn(conn_id, out, PG_INPUT_LEN - 4u));
}

void pg_output_build(const struct pg_output *pdu, uint32_t conn_id, uint8_t *out)
{
    put16(&out[0], pdu->seq);
    out[2] = pdu->outputs;
    out[3] = pdu->ch_status;
    put32(&out[4], pg_crc32_conn(conn_id, out, PG_OUTPUT_LEN - 4u));
}

void pg_xstate_build(const struct pg_xstate *pdu, uint32_t conn_id, uint8_t *out)
{
    put16(&out[0], pdu->seq);
    put16(&out[2], pdu->inputs);
    out[4] = pdu->state;
    out[5] = pdu->outputs;
    put16(&out[6], pdu->faults);
    put32(&out[8], pg_crc32_conn(conn_id, out, PG_XSTATE_LEN - 4u));
}

void pg_status_build(const struct pg_status *pdu, uint8_t *out)
{
    /* STATUS carries no CRC-32 of its own; only the transport CRC covers it. */
    out[0] = pdu->state;
    put16(&out[1], pdu->faults);
    out[3] = pdu->last_comm_error;
    put16(&out[4], pdu->comm_error_count);
    out[6] = (uint8_t)pdu->strokes;
    out[7] = (uint8_t)0u;
}

bool pg_input_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_input *pdu)
{
    if (len != PG_INPUT_LEN || !crc_of_pdu_ok(buf, len, conn_id)) {
        return false;
    }
    pdu->seq = get16(&buf[0]);
    pdu->inputs = get16(&buf[2]);
    pdu->io_status = buf[4];
    return true;
}

bool pg_output_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_output *pdu)
{
    if (len != PG_OUTPUT_LEN || !crc_of_pdu_ok(buf, len, conn_id)) {
        return false;
    }
    pdu->seq = get16(&buf[0]);
    pdu->outputs = buf[2];
    pdu->ch_status = buf[3];
    return true;
}

bool pg_xstate_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_xstate *pdu)
{
    if (len != PG_XSTATE_LEN || !crc_of_pdu_ok(buf, len, conn_id)) {
        return false;
    }
    pdu->seq = get16(&buf[0]);
    pdu->inputs = get16(&buf[2]);
    pdu->state = buf[4];
    pdu->outputs = buf[5];
    pdu->faults = get16(&buf[6]);
    return true;
}

bool pg_status_check(const uint8_t *buf, size_t len, struct pg_status *pdu)
{
    if (len != PG_STATUS_LEN) {
        return false;
    }
    pdu->state = buf[0];
    pdu->faults = get16(&buf[1]);
    pdu->last_comm_error = buf[3];
    pdu->comm_error_count = get16(&buf[4]);
    pdu->strokes = buf[6];
    return true;
}

static bool pdu_len_ok(size_t len)
{
    return len == PG_INPUT_LEN || len == PG_OUTPUT_LEN || len == PG_XSTATE_LEN ||
           len == PG_STATUS_LEN;
}

enum pg_class pg_classify(const uint8_t *pdu, size_t len, uint32_t conn_id, bool *synced,
                          uint16_t *expect)
{
    if (!pdu_len_ok(len) || !crc_of_pdu_ok(pdu, len, conn_id)) {
        *synced = false;
        return PG_CLASS_CRC;
    }
    uint16_t seq = get16(&pdu[0]);

    if (*synced && seq != *expect) {
        *synced = false;
        return PG_CLASS_SEQUENCE;
    }
    *synced = true;
    *expect = (uint16_t)(seq + 1u);
    return PG_CLASS_OK;
}