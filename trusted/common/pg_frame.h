/* PressGuard transport frames (spec section 3).
 *
 * A frame is 0x7E | dst | src | type | len | payload (len bytes) | crc16, the CRC-16
 * high byte first over dst..payload. n3 is a black channel: it rewrites any of this, so a good
 * transport CRC proves nothing about the payload.
 *
 * A frame whose type has a fixed payload length (all five do) must carry exactly that length.
 * Frames of a type that is not in the table must carry the same bytes, but a frame with an
 * unknown type and a good CRC is delivered all the same: n3 forwards what it does not read.
 * Pure C11: nothing here allocates, prints or blocks.
 */
#ifndef PG_FRAME_H
#define PG_FRAME_H

#include <stddef.h>
#include <stdint.h>

#define PG_SYNC 0x7Eu
#define PG_OVERHEAD 7u /* sync + dst + src + type + len + two CRC bytes */
#define PG_MAX_PAYLOAD 32u
#define PG_MAX_FRAME (PG_OVERHEAD + PG_MAX_PAYLOAD)

#define PG_ADDR_A 0x0Au
#define PG_ADDR_B 0x0Bu
#define PG_ADDR_IO 0x10u
#define PG_ADDR_HMI 0x40u

#define PG_TYPE_INPUT 0x01u
#define PG_TYPE_OUTPUT 0x02u
#define PG_TYPE_XSTATE 0x10u
#define PG_TYPE_STATUS 0x20u
#define PG_TYPE_HMI 0x30u

#define PG_INPUT_LEN 9u
#define PG_OUTPUT_LEN 8u
#define PG_XSTATE_LEN 12u
#define PG_STATUS_LEN 8u
#define PG_HMI_LEN 1u

/* HMI commands (payload of type 0x30, HMI -> both channels). */
#define PG_HMI_CMD_START 0x01u
#define PG_HMI_CMD_MUTE_CURTAIN 0x02u
#define PG_HMI_CMD_ACK 0x03u

#define PG_POLY 0x1021u
#define PG_CRC_INIT 0xFFFFu

struct pg_frame {
    uint8_t dst;
    uint8_t src;
    uint8_t type;
    const uint8_t *payload; /* inside the parser buffer, valid until the next feed */
    size_t payload_len;
};

/* The fixed payload length of type, or 0 when the type is not one of the five. */
size_t pg_type_len(uint8_t type);

/* CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor. */
uint16_t pg_crc16(const uint8_t *buf, size_t len);

/* Serialise a frame (len <= PG_MAX_PAYLOAD) into out (PG_MAX_FRAME bytes or more). The CRC covers
 * dst, src, type, len and the payload. Returns the frame length (len + PG_OVERHEAD). */
size_t pg_frame_build(uint8_t dst, uint8_t src, uint8_t type, const uint8_t *payload, size_t len,
                      uint8_t *out);

/* Byte-at-a-time parser for UART interrupt handlers; one per line and node. buf holds
 * PG_MAX_FRAME + 1 bytes at most, so its PG_MAX_FRAME + 2 bytes always suffice. */
struct pg_parser {
    uint8_t buf[PG_MAX_FRAME + 2u];
    size_t have;     /* unconsumed bytes, buf[0] is 0x7E while have > 0 */
    size_t consumed; /* bytes of a delivered frame, still at the front of buf until the next feed */
    uint32_t crc_errors;
    uint32_t len_errors; /* length above PG_MAX_PAYLOAD, or not the type's fixed length */
    uint32_t sync_skips;
    uint32_t frames;
};

/* Drop everything the parser holds and zero its counters. */
void pg_parser_init(struct pg_parser *p);

/* Feed one received byte. Returns 1 when it completes a good frame and fills *f (its payload
 * points into p->buf); returns 0 otherwise. */
int pg_parser_feed(struct pg_parser *p, uint8_t byte, struct pg_frame *f);

/* Little-endian payload helpers. */
void pg_put16(uint8_t *p, uint16_t v);
void pg_put32(uint8_t *p, uint32_t v);
uint16_t pg_get16(const uint8_t *p);
uint32_t pg_get32(const uint8_t *p);

#endif