/* HALO framing and CRC-16 (spec section 3).
 *
 * A frame is 0xA5 | type | len_lo | len_hi | payload (len bytes) | crc_hi | crc_lo. The CRC-16
 * covers type, len and the payload. Pure C11: nothing here allocates, prints or blocks.
 */
#ifndef HALO_FRAME_H
#define HALO_FRAME_H

#include <stddef.h>
#include <stdint.h>

#define HALO_SYNC 0xA5u
#define HALO_OVERHEAD 6u /* sync + type + two length bytes + two CRC bytes */
/* A worst-case SCI_OUT is 8 header bytes plus 32 groups of (4 + 64 x 41) bits: about 10.5 KB. */
#define HALO_MAX_PAYLOAD 10600u
#define HALO_MAX_FRAME (HALO_MAX_PAYLOAD + HALO_OVERHEAD)

#define HALO_POLY 0x1021u
#define HALO_CRC_INIT 0xFFFFu

/* Feed one byte into the running CRC-16/CCITT-FALSE (init 0xFFFF, no reflection, no final xor). */
uint16_t halo_crc16_update(uint16_t crc, uint8_t byte);

/* CRC-16/CCITT-FALSE of len bytes; 0xFFFF for len 0, check value 0x29B1 for "123456789". */
uint16_t halo_crc16(const uint8_t *buf, size_t len);

/* Serialise a frame into out (cap bytes or more). Returns the frame length, or 0 when len is over
 * HALO_MAX_PAYLOAD or the frame does not fit cap. */
size_t halo_frame_build(uint8_t type, const uint8_t *payload, size_t len, uint8_t *out, size_t cap);

/* Byte-at-a-time parser for interrupt handlers; one per UART. buf holds HALO_MAX_PAYLOAD + 7 bytes
 * at most, so its HALO_MAX_PAYLOAD + 8 bytes always suffice. */
struct halo_parser {
    uint8_t buf[HALO_MAX_PAYLOAD + 8u];
    size_t have; /* unconsumed bytes, buf[0] is 0xA5 while have > 0 */
    size_t consumed; /* bytes of a delivered frame, still at the front of buf until the next feed */
    uint32_t crc_errors;
    uint32_t len_errors;
    uint32_t sync_skips;
};

/* Drop everything the parser holds and zero its error counters. */
void halo_parser_init(struct halo_parser *p);

/* Feed one received byte. Returns 1 when it completes a good frame and sets *type, *payload
 * (inside p->buf, valid until the next feed) and *len; returns 0 otherwise. */
int halo_parser_feed(struct halo_parser *p, uint8_t byte, uint8_t *type, const uint8_t **payload,
                     size_t *len);

#endif