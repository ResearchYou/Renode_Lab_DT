/* QuakeNet radio frame (docs/SCENARIO.md section 3): 0x7E | len | type | src | seq | payload |
 * crc16 (high byte first), CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over len..payload.
 * C11, no Zephyr, no allocation, no libm; shared by n7, the test station and the generators.
 */
#ifndef QN_FRAME_H
#define QN_FRAME_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define QN_SYNC 0x7Eu
#define QN_MAX_FRAME 24u
#define QN_MAX_PAYLOAD (QN_MAX_FRAME - 7u)
#define QN_AIR_US_PER_BYTE 1042u

#define QN_TYPE_BEACON 0x01u
#define QN_TYPE_HEARTBEAT 0x10u
#define QN_TYPE_PICK 0x11u
#define QN_TYPE_AMP 0x12u
#define QN_TYPE_ALERT 0x20u
#define QN_TYPE_CANCEL 0x21u

#define QN_BEACON_LEN 7u
#define QN_HEARTBEAT_LEN 7u
#define QN_PICK_LEN 6u
#define QN_AMP_LEN 6u
#define QN_ALERT_LEN 16u
#define QN_CANCEL_LEN 4u

/* TDMA superframe (section 3): 200 ms, slot 0 beacon, 1..6 stations, 7 centre, 20 ms guard. */
#define QN_SUPERFRAME_US 200000u
#define QN_SLOT_US 20000u
#define QN_GUARD_US 20000u
#define QN_STATIONS 6u
#define QN_GUARD_SLOT 8u

struct qn_frame {
    uint8_t len;
    uint8_t type;
    uint8_t src;
    uint8_t seq;
    uint8_t payload_len;
    bool crc_ok;
};

struct qn_decoded {
    uint8_t type;
    uint8_t src;
    uint8_t seq;
    uint8_t payload_len;
    bool crc_ok;
};

static inline uint16_t qn_crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFFu;

    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

/* Build one frame into dst (at least QN_MAX_FRAME bytes); returns the byte count or 0. */
static inline size_t qn_frame_build(uint8_t *dst, uint8_t type, uint8_t src, uint8_t seq,
                                    const uint8_t *payload, size_t payload_len)
{
    uint16_t crc;

    if (payload_len > QN_MAX_PAYLOAD) {
        return 0;
    }
    dst[0] = QN_SYNC;
    dst[1] = (uint8_t)(payload_len + 3u);
    dst[2] = type;
    dst[3] = src;
    dst[4] = seq;
    for (size_t i = 0; i < payload_len; i++) {
        dst[5 + i] = payload[i];
    }
    /* CRC over len..payload: the len byte and the 3 + plen bytes after it */
    crc = qn_crc16(&dst[1], 4u + payload_len);
    dst[5 + payload_len] = (uint8_t)(crc >> 8);
    dst[6 + payload_len] = (uint8_t)(crc & 0xFFu);
    return 7u + payload_len;
}

/* Decode a complete frame buffer of total length n (sync at 0, at most QN_MAX_FRAME): the
 * frame is 7 + payload bytes; the len field counts type..payload (3 + plen). */
static inline bool qn_frame_decode(const uint8_t *buf, size_t n, struct qn_decoded *out)
{
    uint16_t got;

    if (n < 7u || n > QN_MAX_FRAME || buf[0] != QN_SYNC) {
        return false;
    }
    if ((size_t)buf[1] + 4u != n) {
        return false;
    }
    out->type = buf[2];
    out->src = buf[3];
    out->seq = buf[4];
    out->payload_len = (uint8_t)(buf[1] - 3u);
    got = (uint16_t)((uint16_t)buf[5 + out->payload_len] << 8) |
          (uint16_t)buf[6 + out->payload_len];
    out->crc_ok = got == qn_crc16(buf + 1, 4u + out->payload_len);
    return true;
}

static inline uint32_t qn_air_us(size_t bytes)
{
    return (uint32_t)bytes * QN_AIR_US_PER_BYTE;
}

/* The slot index a byte at network time t_us falls in: 0..7, or QN_GUARD_SLOT. */
static inline uint32_t qn_slot_at(uint32_t t_us)
{
    uint32_t ph = t_us % QN_SUPERFRAME_US;

    if (ph < QN_SUPERFRAME_US - QN_GUARD_US) {
        return ph / QN_SLOT_US;
    }
    return QN_GUARD_SLOT;
}

static inline uint32_t qn_slot_start_us(uint32_t slot)
{
    return slot * QN_SLOT_US;
}

/* Little-endian field helpers (payload packed by hand, no struct casting). */
static inline void qn_put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)(v >> 8);
}

static inline void qn_put_u32(uint8_t *p, uint32_t v)
{
    qn_put_u16(p, (uint16_t)(v & 0xFFFFu));
    qn_put_u16(p + 2, (uint16_t)(v >> 16));
}

static inline uint16_t qn_get_u16(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static inline uint32_t qn_get_u32(const uint8_t *p)
{
    return (uint32_t)qn_get_u16(p) | ((uint32_t)qn_get_u16(p + 2) << 16);
}

#endif