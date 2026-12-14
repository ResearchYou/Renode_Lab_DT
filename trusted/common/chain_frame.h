/* VoltChain chain framing and records (spec section 3).
 *
 * A frame is 0xA5 | len | cmd | addr | payload (len - 2 bytes) | crc16, with the high CRC byte
 * first. len counts cmd, addr and payload. Pure C11: nothing here allocates, prints or blocks.
 */
#ifndef CHAIN_FRAME_H
#define CHAIN_FRAME_H

#include <stddef.h>
#include <stdint.h>

#define CHAIN_SYNC 0xA5u
#define CHAIN_OVERHEAD 6u  /* sync + len + cmd + addr + two CRC bytes */
#define CHAIN_MAX_PAYLOAD 64u
#define CHAIN_MAX_FRAME (CHAIN_MAX_PAYLOAD + CHAIN_OVERHEAD)
#define CHAIN_MIN_LEN 2u /* cmd + addr, no payload */

#define CHAIN_POLY 0x1021u
#define CHAIN_CRC_INIT 0xFFFFu

/* Parse errors, all negative. A frame that ends before its CRC is CHAIN_ERR_SHORT; a full
 * frame whose CRC does not match (or holds a stray trailing byte) is CHAIN_ERR_CRC. */
#define CHAIN_ERR_SYNC (-1)
#define CHAIN_ERR_SHORT (-2)
#define CHAIN_ERR_LEN (-3)
#define CHAIN_ERR_CRC (-4)

#define CHAIN_CMD_AUTO_ADDRESS 0x01u
#define CHAIN_CMD_SNAPSHOT 0x02u
#define CHAIN_CMD_READ_ALL 0x03u
#define CHAIN_CMD_READ_ONE 0x04u
#define CHAIN_CMD_SET_BALANCE 0x05u
#define CHAIN_CMD_PING 0x06u

#define CHAIN_RECORD_LEN 15u
#define CHAIN_RECORD_SHUNT_LEN 19u /* CMU 1 adds pack current and pack voltage */
#define CHAIN_RECORD_MAX CHAIN_RECORD_SHUNT_LEN
#define CHAIN_STATUS_VALID 0x01u
#define CHAIN_STATUS_BALANCING 0x02u
#define CHAIN_STATUS_OPEN_WIRE 0x04u

struct chain_frame {
    uint8_t cmd;
    uint8_t addr;
    const uint8_t *payload;
    size_t payload_len;
};

/* CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor. */
uint16_t chain_crc16(const uint8_t *buf, size_t len);

/* Serialise a frame (n <= CHAIN_MAX_PAYLOAD) into out (CHAIN_MAX_FRAME bytes or more). The CRC
 * covers len, cmd, addr and the payload. Returns the frame length (n + CHAIN_OVERHEAD). */
size_t chain_frame_build(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t *out);

/* Check and split one frame. payload points into buf. Returns 0, or CHAIN_ERR_SYNC /
 * CHAIN_ERR_SHORT / CHAIN_ERR_LEN / CHAIN_ERR_CRC, checked in that order. */
int chain_frame_parse(const uint8_t *buf, size_t len, struct chain_frame *f);

/* The 15-byte CMU record: addr, seq, v1..v4 (mV), t1, t2 (0.1 degC), status. CMU 1 appends pack
 * current (0.1 A, positive = discharge) and pack voltage (10 mV) for 19 bytes. Multi-byte fields
 * are big-endian. seq is the number of SNAPSHOT frames this CMU has latched, modulo 256, so the
 * BMU can tell a CMU that missed the last SNAPSHOT (its seq lags the others). */
struct chain_record {
    uint8_t addr;
    uint8_t seq;
    uint16_t mv[4];
    int16_t ddegc[2];
    uint8_t status;
    int16_t pack_da;
    uint16_t pack_10mv;
};

size_t chain_rec_encode(const struct chain_record *r, int with_shunt, uint8_t *out); /* out: CHAIN_RECORD_MAX */
int chain_rec_decode(const uint8_t *buf, size_t len, struct chain_record *r);

#endif