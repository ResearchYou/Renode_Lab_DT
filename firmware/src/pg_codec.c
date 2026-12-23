/* TODO 1 (pg_codec.c): Safety codec.
 * Implement the transport frame CRC-16 and the safety PDU CRC-32 with the implicit connection
 * id. Build and check the INPUT, OUTPUT, XSTATE and STATUS PDUs, and classify received
 * telegrams as ok, crc or sequence while tracking the expected sequence number.
 */
#include "pg_codec.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

uint16_t pg_crc16(const uint8_t *data, size_t len)
{
    (void)data;
    (void)len;
    return 0u;
}

uint32_t pg_crc32(const uint8_t *data, size_t len)
{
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
    (void)dst;
    (void)src;
    (void)type;
    (void)payload;
    (void)len;
    (void)out;
    return 0u;
}

bool pg_frame_parse(const uint8_t *buf, size_t len, struct pg_rx_frame *f)
{
    (void)buf;
    (void)len;
    (void)f;
    return false;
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
    (void)pdu;
    memset(out, 0, PG_STATUS_LEN);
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
    (void)buf;
    (void)len;
    if (pdu != NULL) {
        memset(pdu, 0, sizeof(*pdu));
    }
    return false;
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