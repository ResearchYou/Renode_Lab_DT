/* VoltChain chain protocol (spec section 3).
 *
 * Frame: 0xA5 | len | cmd | addr | payload (len - 2 bytes) | crc16, high CRC byte first.
 * len counts cmd, addr and payload. CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no
 * reflection, no final xor) over everything from len through the payload. A CMU drops a frame
 * with a bad CRC or a bad length and never answers it.
 *
 * The BMU sends commands down; responses travel up. Each CMU forwards a frame 200 us per hop.
 * Answer cmd is 0x80 | cmd; an error answer is 0xC0 | cmd with one error byte:
 *   0x01 bad payload, 0x02 thermal balance limit, 0x03 not addressed yet.
 */
#ifndef CHAIN_H
#define CHAIN_H

#include <stddef.h>
#include <stdint.h>

#define CHAIN_SYNC 0xA5u
#define CHAIN_OVERHEAD 6u /* sync, len, cmd, addr and two CRC bytes */
#define CHAIN_MIN_LEN 2u  /* len of a frame with no payload: cmd + addr */
#define CHAIN_MAX_PAYLOAD 64u
#define CHAIN_MAX_FRAME (CHAIN_MAX_PAYLOAD + CHAIN_OVERHEAD)

#define CHAIN_POLY 0x1021u
#define CHAIN_CRC_INIT 0xFFFFu

/* Parse errors, all negative. */
#define CHAIN_ERR_SYNC (-1)
#define CHAIN_ERR_SHORT (-2)
#define CHAIN_ERR_LEN (-3)
#define CHAIN_ERR_CRC (-4)

/* Commands (down). A CMU answers with 0x80 | cmd, an error with 0xC0 | cmd. */
#define CHAIN_CMD_AUTO_ADDRESS 0x01u /* addr 0, payload: next address (1 byte); answer 0x81 count */
#define CHAIN_CMD_SNAPSHOT 0x02u     /* addr 0, no payload, no answer */
#define CHAIN_CMD_READ_ALL 0x03u     /* addr 0, answer 0x83 with all records (4..1) */
#define CHAIN_CMD_READ_ONE 0x04u     /* addr 1..4, answer 0x84 with that record */
#define CHAIN_CMD_SET_BALANCE 0x05u  /* addr 1..4, mask + duration (units of 0.1 pack minute); answer 0x85 echo, error 0xC5 */
#define CHAIN_CMD_PING 0x06u         /* addr 1..4, hop counter; answer 0x86 with counter + hops */

#define CHAIN_RSP_FLAG 0x80u
#define CHAIN_ERR_FLAG 0xC0u

#define CHAIN_ERR_BAD_PAYLOAD 0x01u
#define CHAIN_ERR_BALANCE_LIMIT 0x02u
#define CHAIN_ERR_NOT_ADDRESSED 0x03u

#define CHAIN_MODULES 4u

/* Record: addr, seq, v1..v4 (uint16 mV), t1, t2 (int16 0.1 degC), status. CMU 1 appends
 * pack current (int16 0.1 A, positive = discharge) and pack voltage (uint16 10 mV). Multi-byte
 * fields are big-endian. seq counts the SNAPSHOT frames this CMU latched, modulo 256. */
#define CHAIN_RECORD_LEN 15u
#define CHAIN_RECORD_SHUNT_LEN 19u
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

struct chain_record {
    uint8_t addr;
    uint8_t seq;
    uint16_t mv[4];
    int16_t ddegc[2];
    uint8_t status;
    int16_t pack_da;
    uint16_t pack_10mv;
};

/* CRC-16/CCITT-FALSE. */
uint16_t crc16_ccitt(const uint8_t *buf, size_t len);

/* Serialise a frame (n <= CHAIN_MAX_PAYLOAD) into out (at least CHAIN_MAX_FRAME bytes).
 * Returns the frame length (n + CHAIN_OVERHEAD). */
size_t frame_build(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t *out);

/* Check and split one frame; payload points into buf. Returns 0 or CHAIN_ERR_SYNC /
 * CHAIN_ERR_SHORT / CHAIN_ERR_LEN / CHAIN_ERR_CRC, checked in that order. */
int frame_parse(const uint8_t *buf, size_t len, struct chain_frame *f);

/* Build an error answer 0xC0 | cmd with the one error byte as payload. */
size_t frame_build_error(uint8_t cmd, uint8_t addr, uint8_t code, uint8_t *out);

/* Decode a 15- or 19-byte record (big-endian). Returns 0 or CHAIN_ERR_LEN. */
int chain_rec_decode(const uint8_t *buf, size_t len, struct chain_record *r);

/* Auto-address the chain starting at address 1. Returns the number of modules the last CMU
 * reports (0 on timeout or error). */
uint8_t chain_auto_address(void);

/* Send a command and wait for its answer (0x80 | cmd; errors 0xC0 | cmd are kept in the
 * frame). retries is the number of extra attempts after the first. Timeout grows with the
 * address (one hop per module). Returns 0 or a negative CHAIN_ERR_*. */
int chain_transact(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t retries,
                   struct chain_frame *rsp, uint8_t *rsp_buf, size_t rsp_buf_len);

/* Send a command without waiting for an answer (SNAPSHOT, where the wire has to stay quiet
 * until the CMUs have latched). */
void chain_send_raw(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n);

#endif