#include "modbus.h"

#define CRC_POLY 0xA001u
#define CRC_INIT 0xFFFFu
#define CRC_BITS_PER_BYTE 8u
#define READ_BYTES_PER_REG 2u
#define READ_PREFIX_LEN 3u /* unit fc byte count */
#define EXC_MIN_LEN 5u     /* unit fc | 0x80, the code and its CRC */

static uint8_t low_byte(uint16_t v)
{
    return (uint8_t)(v & 0xFFu);
}

static uint8_t high_byte(uint16_t v)
{
    return (uint8_t)(v >> 8);
}

/* CRC-16/MODBUS, given in the starter. */
uint16_t mb_crc16(const uint8_t *buf, size_t len)
{
    uint16_t crc = CRC_INIT;

    for (size_t i = 0; i < len; i++) {
        crc ^= buf[i];
        for (unsigned bit = 0; bit < CRC_BITS_PER_BYTE; bit++) {
            crc = (crc & 1u) != 0u ? (uint16_t)((crc >> 1) ^ CRC_POLY) : (uint16_t)(crc >> 1);
        }
    }
    return crc;
}

static bool is_write_multi(uint8_t fc)
{
    return fc == FC_WRITE_MULTIPLE;
}

/* Request builder, given in the starter. */
size_t mb_build_request(uint8_t unit, uint8_t fc, uint16_t addr, uint16_t value, const uint16_t *vals,
                        uint8_t *out, size_t max)
{
    size_t len;

    switch (fc) {
    case FC_READ_COILS:
    case FC_READ_HOLDING:
    case FC_READ_INPUT:
    case FC_WRITE_COIL:
    case FC_WRITE_HOLDING:
        len = MB_FIXED_REQ_LEN;
        break;
    case FC_WRITE_MULTIPLE:
        if (vals == NULL) {
            return 0u;
        }
        len = MB_MULTI_HDR_LEN + 2u * (size_t)value;
        break;
    default:
        return 0u;
    }
    if (len + MB_CRC_LEN > max) {
        return 0u;
    }
    out[0] = unit;
    out[1] = fc;
    out[2] = high_byte(addr);
    out[3] = low_byte(addr);
    out[4] = high_byte(value);
    out[5] = low_byte(value);
    if (is_write_multi(fc)) {
        out[6] = (uint8_t)(READ_BYTES_PER_REG * (size_t)value);
        for (size_t i = 0; i < value; i++) {
            out[MB_MULTI_HDR_LEN + 2u * i] = high_byte(vals[i]);
            out[MB_MULTI_HDR_LEN + 2u * i + 1u] = low_byte(vals[i]);
        }
    }
    uint16_t crc = mb_crc16(out, len);

    out[len] = low_byte(crc);
    out[len + 1u] = high_byte(crc);
    return len + MB_CRC_LEN;
}

static enum mb_parse check_crc(const uint8_t *frame, size_t len)
{
    uint16_t crc = mb_crc16(frame, len - MB_CRC_LEN);

    return frame[len - MB_CRC_LEN] == low_byte(crc) && frame[len - 1u] == high_byte(crc) ? MB_PARSE_OK : MB_PARSE_CRC;
}

/* The length a normal reply must have for its byte count, or 0 when the count cannot match it. */
static size_t expected_len(uint8_t fc, uint8_t byte_count)
{
    switch (fc) {
    case FC_READ_COILS:
        return READ_PREFIX_LEN + (size_t)(byte_count + 7u) / 8u + MB_CRC_LEN;
    case FC_READ_HOLDING:
    case FC_READ_INPUT:
        if (byte_count % READ_BYTES_PER_REG != 0u) {
            return 0u;
        }
        return READ_PREFIX_LEN + (size_t)byte_count + MB_CRC_LEN;
    case FC_WRITE_COIL:
    case FC_WRITE_HOLDING:
    case FC_WRITE_MULTIPLE:
        /* the echo: unit fc addr(2) value-or-count(2) */
        return MB_FIXED_REQ_LEN + MB_CRC_LEN;
    default:
        return 0u;
    }
}

/* Response parser, given in the starter. */
enum mb_parse mb_parse_response(uint8_t unit, uint8_t fc, const uint8_t *frame, size_t len, uint8_t *byte_count,
                                uint8_t *exception)
{
    *byte_count = 0u;
    *exception = 0u;
    if (len < EXC_MIN_LEN || len > MB_RESP_MAX) {
        return MB_PARSE_TOO_SHORT;
    }
    enum mb_parse crc = check_crc(frame, len);

    if (crc != MB_PARSE_OK) {
        return crc;
    }
    if (frame[0] != unit) {
        return MB_PARSE_UNIT;
    }
    if (frame[1] == (uint8_t)(fc | FC_EXCEPTION_BIT)) {
        if (len != EXC_MIN_LEN) {
            return MB_PARSE_LENGTH;
        }
        *exception = frame[2];
        return MB_PARSE_EXCEPTION;
    }
    if (frame[1] != fc) {
        return MB_PARSE_FC;
    }
    if (fc == FC_READ_COILS || fc == FC_READ_HOLDING || fc == FC_READ_INPUT) {
        *byte_count = frame[2];
        if (*byte_count > MB_RESP_MAX) {
            return MB_PARSE_BYTE_COUNT;
        }
    }
    if (len != expected_len(fc, *byte_count)) {
        return MB_PARSE_LENGTH;
    }
    return MB_PARSE_OK;
}

uint16_t mb_read_word(const uint8_t *frame, size_t len, size_t index)
{
    size_t at = READ_PREFIX_LEN + READ_BYTES_PER_REG * index;

    if (at + READ_BYTES_PER_REG > len) {
        return 0u;
    }
    return (uint16_t)(((uint16_t)frame[at] << 8) | frame[at + 1u]);
}