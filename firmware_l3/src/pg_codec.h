/* PressGuard safety codec (spec section 3, TODO 1).
 *
 * CRC-16/CCITT-FALSE for the transport frame and IEEE CRC-32 with the implicit connection id
 * for the safety PDUs (INPUT, OUTPUT, XSTATE). A PDU's CRC covers conn_id (u32 LE) || payload
 * without the CRC field itself, so a telegram from another connection fails as `crc`.
 */
#ifndef PG_CODEC_H
#define PG_CODEC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pressguard.h"

struct pg_input {
    uint16_t seq;
    uint16_t inputs;
    uint8_t io_status;
};

struct pg_output {
    uint16_t seq;
    uint8_t outputs;
    uint8_t ch_status;
};

struct pg_xstate {
    uint16_t seq;
    uint16_t inputs;
    uint8_t state;
    uint8_t outputs;
    uint16_t faults;
};

struct pg_status {
    uint8_t state;
    uint16_t faults;
    uint8_t last_comm_error;
    uint16_t comm_error_count;
    uint16_t strokes;
};

/* A received transport frame; payload points into the caller's frame buffer. */
struct pg_rx_frame {
    uint8_t dst;
    uint8_t src;
    uint8_t type;
    const uint8_t *payload;
    size_t len;
};

enum pg_class {
    PG_CLASS_OK = 0,
    PG_CLASS_CRC,
    PG_CLASS_SEQUENCE,
};

/* CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor. */
uint16_t pg_crc16(const uint8_t *data, size_t len);

/* IEEE CRC-32 (reflected, poly 0xEDB88320, init and final xor 0xFFFFFFFF) over len bytes; the
 * check value of "123456789" is 0xCBF43926. */
uint32_t pg_crc32(const uint8_t *data, size_t len);

/* The same CRC-32 over conn_id as a little-endian u32 followed by len bytes (the implicit
 * connection id of section 3); with the id folded in, even conn_id 0 gives 0x22896B0A. */
uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len);

/* Build a transport frame into out (PG_MAX_FRAME bytes or more); returns its length, or 0 when
 * len > PG_MAX_PAYLOAD. CRC-16 covers dst..payload, high byte first. */
size_t pg_frame_build(uint8_t dst, uint8_t src, uint8_t type, const uint8_t *payload, size_t len,
                      uint8_t *out);

/* Check one complete transport frame in buf. Returns true when the sync, length and CRC-16 hold
 * and fills *f with pointers into buf. */
bool pg_frame_parse(const uint8_t *buf, size_t len, struct pg_rx_frame *f);

/* PDU builders: out holds PG_INPUT_LEN / PG_OUTPUT_LEN / PG_XSTATE_LEN / PG_STATUS_LEN bytes. */
void pg_input_build(const struct pg_input *pdu, uint32_t conn_id, uint8_t *out);
void pg_output_build(const struct pg_output *pdu, uint32_t conn_id, uint8_t *out);
void pg_xstate_build(const struct pg_xstate *pdu, uint32_t conn_id, uint8_t *out);
void pg_status_build(const struct pg_status *pdu, uint8_t *out);

/* PDU checks: true when the length is right and the CRC-32 holds with conn_id. The fields are
 * written only when it returns true. STATUS has no CRC-32 of its own (section 3). */
bool pg_input_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_input *pdu);
bool pg_output_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_output *pdu);
bool pg_xstate_check(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_xstate *pdu);
bool pg_status_check(const uint8_t *buf, size_t len, struct pg_status *pdu);

/* Classify a received telegram: crc (length or CRC-32 wrong with this connection id), sequence
 * (CRC good, seq != expect), or ok. A valid telegram sets expect = seq + 1 and `synced`;
 * unsynchronised (synced false, after any error or reset) the first good-CRC telegram is valid
 * and sets expect. An error clears synced. */
enum pg_class pg_classify(const uint8_t *pdu, size_t len, uint32_t conn_id, bool *synced,
                          uint16_t *expect);

#endif