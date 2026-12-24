/* TODO 1 (pg_codec.c): Safety codec.
 * Given: byte order helpers, the transport frame with its CRC-16, and the STATUS PDU.
 * Write: the safety CRC-32 with the implicit connection id, the INPUT, OUTPUT and XSTATE PDUs
 * (build and check), and the classification of a received telegram as ok, crc or sequence.
 */
#include "pg_codec.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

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

uint32_t pg_crc32(const uint8_t *data, size_t len)
{
    (void)put32;
    (void)get32;
    (void)data;
    (void)len;
    return 0u;
}

uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len)
{
    (void)conn_id;
    (void)data;
    (void)len;
    return 0u;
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

void pg_input_build(const struct pg_input *pdu, uint32_t conn_id, uint8_t *out)
{
    (void)pdu;
    (void)conn_id;
    memset(out, 0, PG_INPUT_LEN);
}

void pg_output_build(const struct pg_output *pdu, uint32_t conn_id, uint8_t *out)
{
    (void)pdu;
    (void)conn_id;
    memset(out, 0, PG_OUTPUT_LEN);
}

void pg_xstate_build(const struct pg_xstate *pdu, uint32_t conn_id, uint8_t *out)
{
    (void)pdu;
    (void)conn_id;
    memset(out, 0, PG_XSTATE_LEN);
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
    (void)buf;
    (void)len;
    (void)conn_id;
    if (pdu != NULL) {
        memset(pdu, 0, sizeof(*pdu));
    }
    return false;
}

bool pg_output_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_output *pdu)
{
    (void)buf;
    (void)len;
    (void)conn_id;
    if (pdu != NULL) {
        memset(pdu, 0, sizeof(*pdu));
    }
    return false;
}

bool pg_xstate_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_xstate *pdu)
{
    (void)buf;
    (void)len;
    (void)conn_id;
    if (pdu != NULL) {
        memset(pdu, 0, sizeof(*pdu));
    }
    return false;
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

enum pg_class pg_classify(const uint8_t *pdu, size_t len, uint32_t conn_id, bool *synced,
                          uint16_t *expect)
{
    (void)pdu;
    (void)len;
    (void)conn_id;
    (void)expect;
    if (synced != NULL) {
        *synced = false;
    }
    return PG_CLASS_CRC;
}
