/*
 * PressGuard spike frames: the SPEC section 3 transport frame and the PDU CRC.
 * Self-contained on purpose, so the spike does not depend on later work.
 */

#ifndef PG_CODEC_H
#define PG_CODEC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PG_SYNC 0x7Eu
/* sync + dst + src + type + len + crc16 */
#define PG_OVERHEAD 7u
#define PG_MAX_PAYLOAD 32u
#define PG_MAX_FRAME (PG_OVERHEAD + PG_MAX_PAYLOAD)

enum pg_type {
	PG_TYPE_INPUT = 0x01u,
	PG_TYPE_OUTPUT = 0x02u,
	PG_TYPE_XSTATE = 0x10u,
	PG_TYPE_STATUS = 0x20u,
	PG_TYPE_HMI = 0x30u,
};

/* Fixed payload lengths; anything else is malformed. */
#define PG_INPUT_LEN 9u
#define PG_OUTPUT_LEN 8u
#define PG_XSTATE_LEN 14u
#define PG_STATUS_LEN 9u
#define PG_HMI_LEN 1u

/* How many payload bytes the receiver reads once the length byte arrived. */
uint8_t pg_payload_len(uint8_t type);

uint16_t pg_crc16(const uint8_t *data, size_t len);
/* crc32 over a connection id and ``len`` data bytes, all little-endian. */
uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len);
/* data already carries the crc32 field at its end. */
bool pg_crc32_ok(uint32_t conn_id, const uint8_t *data, size_t len);

/* dst..payload with crc16 appended; returns the frame length. */
size_t pg_build(uint8_t *out, uint8_t dst, uint8_t src, uint8_t type, const uint8_t *payload, uint8_t len);
/* the frame has a full header and its payload; the crc16 covers ``frame[1..len-2]``. */
bool pg_transport_ok(const uint8_t *frame, size_t len);

/* Payload fields. */
void pg_put16(uint8_t *p, uint16_t value);
void pg_put32(uint8_t *p, uint32_t value);
uint16_t pg_get16(const uint8_t *p);
uint32_t pg_get32(const uint8_t *p);

#endif