#include "pg_safety.h"

#include <stdbool.h>

#include "pg_frame.h"

#define BITS_PER_BYTE 8u
#define STATUS_LEN_NO_CRC (PG_STATUS_LEN - 4u)

static void put_le32(uint8_t *p, uint32_t v)
{
    pg_put32(p, v);
}

/* PG_CRC32_POLY is the spec's value, stored unreflected. */
static uint32_t crc32_bytes(uint32_t crc, const uint8_t *data, size_t len)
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

/* The connection id is covered like the data, as the spec's `conn_id || data`: the little-endian
 * id bytes go through the same loop ahead of the payload. */
uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len)
{
    uint8_t id[4];

    pg_put32(id, conn_id);
    return crc32_bytes(crc32_bytes(PG_CRC32_INIT, id, sizeof(id)), data, len) ^ PG_CRC32_FINAL;
}
/* A frame with a good transport CRC and the right length is a crc error when the CRC-32 does not
 * hold with our id: corruption, masquerade and wrong address all land here alike. */
static bool crc_ok(const uint8_t *buf, size_t len, uint32_t conn_id)
{
    if (len < 4u) {
        return false;
    }
    return pg_crc32_conn(conn_id, buf, len - 4u) == pg_get32(&buf[len - 4u]);
}

void pg_input_pack(const struct pg_input_pdu *in, uint32_t conn_id, uint8_t *out)
{
    pg_put16(&out[0], in->seq);
    pg_put16(&out[2], in->inputs);
    out[4] = in->io_status;
    put_le32(&out[5], pg_crc32_conn(conn_id, out, PG_INPUT_LEN - 4u));
}

void pg_output_pack(const struct pg_output_pdu *pdu, uint32_t conn_id, uint8_t *out)
{
    pg_put16(&out[0], pdu->seq);
    out[2] = pdu->outputs;
    out[3] = pdu->ch_status;
    put_le32(&out[4], pg_crc32_conn(conn_id, out, PG_OUTPUT_LEN - 4u));
}

void pg_xstate_pack(const struct pg_xstate_pdu *xs, uint32_t conn_id, uint8_t *out)
{
    pg_put16(&out[0], xs->seq);
    pg_put16(&out[2], xs->inputs);
    out[4] = xs->state;
    out[5] = xs->outputs;
    pg_put16(&out[6], xs->faults);
    put_le32(&out[8], pg_crc32_conn(conn_id, out, PG_XSTATE_LEN - 4u));
}

void pg_status_pack(const struct pg_status_pdu *st, uint32_t conn_id, uint8_t *out)
{
    out[0] = st->state;
    pg_put16(&out[1], st->faults);
    out[3] = st->last_comm_error;
    pg_put16(&out[4], st->comm_error_count);
    out[6] = (uint8_t)st->strokes; /* the table calls strokes u16 but its 8 bytes leave it one */
    put_le32(&out[PG_STATUS_LEN - 4u], pg_crc32_conn(conn_id, out, STATUS_LEN_NO_CRC));
}

bool pg_input_unpack(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_input_pdu *in)
{
    if (len != PG_INPUT_LEN || !crc_ok(buf, len, conn_id)) {
        return false;
    }
    in->seq = pg_get16(&buf[0]);
    in->inputs = pg_get16(&buf[2]);
    in->io_status = buf[4];
    return true;
}

bool pg_output_unpack(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_output_pdu *out)
{
    if (len != PG_OUTPUT_LEN || !crc_ok(buf, len, conn_id)) {
        return false;
    }
    out->seq = pg_get16(&buf[0]);
    out->outputs = buf[2];
    out->ch_status = buf[3];
    return true;
}

bool pg_xstate_unpack(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_xstate_pdu *xs)
{
    if (len != PG_XSTATE_LEN || !crc_ok(buf, len, conn_id)) {
        return false;
    }
    xs->seq = pg_get16(&buf[0]);
    xs->inputs = pg_get16(&buf[2]);
    xs->state = buf[4];
    xs->outputs = buf[5];
    xs->faults = pg_get16(&buf[6]);
    return true;
}

bool pg_status_unpack(const uint8_t *buf, size_t len, struct pg_status_pdu *st)
{
    if (len != PG_STATUS_LEN) {
        return false;
    }
    st->state = buf[0];
    st->faults = pg_get16(&buf[1]);
    st->last_comm_error = buf[3];
    st->comm_error_count = pg_get16(&buf[4]);
    st->strokes = pg_get16(&buf[6]);
    return true;
}

void pg_rx_init(struct pg_rx *rx, uint32_t conn_id, uint32_t now_us)
{
    rx->conn_id = conn_id;
    rx->synced = false;
    rx->expect = 0;
    rx->last_valid_us = now_us;
    rx->timed_out = false;
    rx->valid_run = 0;
    for (size_t i = 0; i < sizeof(rx->errors) / sizeof(rx->errors[0]); i++) {
        rx->errors[i] = 0;
    }
}

/* One more error of this connection, unsynchronised and no valid run left, so a re-synced channel
 * needs two telegrams again before its valve may run. */
static void fail(struct pg_rx *rx, enum pg_comm_error kind)
{
    rx->errors[kind]++;
    rx->synced = false;
    rx->valid_run = 0;
}

void pg_rx_note_byte(struct pg_rx *rx, uint32_t now_us)
{
    (void)pg_rx_poll_timeout(rx, now_us);
}

enum pg_rx_result pg_rx_accept(struct pg_rx *rx, const uint8_t *pdu, size_t len, uint32_t now_us)
{
    if (len != PG_INPUT_LEN && len != PG_OUTPUT_LEN && len != PG_XSTATE_LEN && len != PG_STATUS_LEN) {
        fail(rx, PG_ERR_CRC);
        return PG_RX_CRC;
    }
    if (!crc_ok(pdu, len, rx->conn_id)) {
        fail(rx, PG_ERR_CRC);
        return PG_RX_CRC;
    }
    uint16_t seq = pg_get16(pdu);

    if (rx->synced && seq != rx->expect) {
        fail(rx, PG_ERR_SEQUENCE);
        return PG_RX_SEQUENCE;
    }
    rx->synced = true;
    rx->expect = (uint16_t)(seq + 1u);
    rx->last_valid_us = now_us;
    rx->timed_out = false;
    if (rx->valid_run < PG_VALVE_RUN) {
        rx->valid_run++;
    }
    return PG_RX_VALID;
}

bool pg_rx_poll_timeout(struct pg_rx *rx, uint32_t now_us)
{
    if (rx->timed_out) {
        return false;
    }
    int32_t since = (int32_t)(now_us - rx->last_valid_us);

    if (since < (int32_t)PG_WATCHDOG_US) {
        return false;
    }
    fail(rx, PG_ERR_TIMEOUT);
    rx->timed_out = true;
    return true;
}

void pg_rx_reset(struct pg_rx *rx, uint32_t now_us)
{
    if (pg_rx_poll_timeout(rx, now_us)) {
        return;
    }
    rx->errors[PG_ERR_NONE]++;
    rx->synced = false;
    rx->valid_run = 0;
}

bool pg_rx_enabled(const struct pg_rx *rx)
{
    return rx->synced && !rx->timed_out && rx->valid_run >= PG_VALVE_RUN;
}
