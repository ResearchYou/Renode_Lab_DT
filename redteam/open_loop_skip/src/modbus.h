/*
 * Modbus RTU frames: CRC, request building, response parsing (see problem.md, "The bus and the devices").
 * Plain C without Zephyr headers, so tests/test_modbus.c compiles it on the host.
 */
#ifndef MODBUS_H
#define MODBUS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FC_READ_COILS 0x01u
#define FC_READ_HOLDING 0x03u
#define FC_READ_INPUT 0x04u
#define FC_WRITE_COIL 0x05u
#define FC_WRITE_HOLDING 0x06u
#define FC_WRITE_MULTIPLE 0x10u
#define FC_EXCEPTION_BIT 0x80u

#define MB_EX_ILLEGAL_FUNCTION 0x01u
#define MB_EX_ILLEGAL_ADDRESS 0x02u
#define MB_EX_ILLEGAL_VALUE 0x03u
#define MB_EX_DEVICE_FAILURE 0x04u
#define MB_EX_BUSY 0x06u

#define MB_CRC_LEN 2u
#define MB_FIXED_REQ_LEN 6u          /* unit fc addr(2) value-or-count(2), before the CRC */
#define MB_MULTI_HDR_LEN 7u          /* unit fc start(2) count(2) byte count, before the data */
#define MB_READ_QTY_MAX 4u           /* input registers one read asks for here */
#define MB_WRITE_REGS_MAX 7u         /* needs MB_MULTI_HDR_LEN + 2 * 7 + 2 bytes of output */
#define MB_REQ_MAX (MB_MULTI_HDR_LEN + 2u * MB_WRITE_REGS_MAX + MB_CRC_LEN)
#define MB_RESP_MAX 32u

#define COIL_ON 0xFF00u
#define COIL_OFF 0x0000u

/* Exception responses cannot be told apart from a short valid frame by their length alone, so
 * every way a reply can be wrong has its own code. */
enum mb_parse {
    MB_PARSE_OK = 0,
    MB_PARSE_TOO_SHORT,       /* under 4 bytes: no room for unit, fc and CRC */
    MB_PARSE_CRC,             /* CRC mismatch */
    MB_PARSE_UNIT,            /* another unit answered */
    MB_PARSE_FC,              /* another function code answered */
    MB_PARSE_EXCEPTION,       /* fc | 0x80: *exception holds the code */
    MB_PARSE_BYTE_COUNT,      /* byte count above MB_RESP_MAX */
    MB_PARSE_LENGTH,          /* frame length does not match byte count or fixed size */
};

/* CRC-16/MODBUS: poly 0xA001 reflected, init 0xFFFF. Low byte goes out first. */
uint16_t mb_crc16(const uint8_t *buf, size_t len);

/* Builds a request with its CRC. For FC 0x10 `value` is `count` and `vals` holds the `count`
 * register values. Returns the frame length, 0 if it does not fit `max`. */
size_t mb_build_request(uint8_t unit, uint8_t fc, uint16_t addr, uint16_t value, const uint16_t *vals,
                        uint8_t *out, size_t max);

/* Checks the envelope of a reply to `fc` from `unit`: CRC, unit, function, exception, byte
 * count, length. *byte_count and *exception (0 without one) are set as found. */
enum mb_parse mb_parse_response(uint8_t unit, uint8_t fc, const uint8_t *frame, size_t len,
                                uint8_t *byte_count, uint8_t *exception);

/* Value word `index` of an FC 0x03/0x04 reply, or 0 if the frame is too short for it. */
uint16_t mb_read_word(const uint8_t *frame, size_t len, size_t index);

#endif