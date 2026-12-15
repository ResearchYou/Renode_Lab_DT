#include "chain_frame.h"

#include <stdbool.h>

static void put_be16(uint8_t *out, uint16_t v)
{
    out[0] = (uint8_t)(v >> 8);
    out[1] = (uint8_t)v;
}

static uint16_t get_be16(const uint8_t *in)
{
    return (uint16_t)(((uint16_t)in[0] << 8) | in[1]);
}

uint16_t chain_crc16(const uint8_t *buf, size_t len)
{
    static const uint16_t tab[16] = {0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
                                     0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF};
    uint16_t crc = CHAIN_CRC_INIT;

    /* Nibble table: a 64-byte frame's CRC is a few hundred table lookups, not 512 bit loops, so
     * the interrupt path stays within the 100 us emulation quantum. */
    for (size_t i = 0; i < len; i++) {
        crc = (uint16_t)((crc << 4) ^ tab[((crc >> 12) ^ (buf[i] >> 4)) & 0x0Fu]);
        crc = (uint16_t)((crc << 4) ^ tab[((crc >> 12) ^ buf[i]) & 0x0Fu]);
    }
    return crc;
}

size_t chain_frame_build(uint8_t cmd, uint8_t addr, const uint8_t *payload, size_t n, uint8_t *out)
{
    size_t pos = 0;

    out[pos++] = CHAIN_SYNC;
    out[pos++] = (uint8_t)(n + 2u);
    out[pos++] = cmd;
    out[pos++] = addr;
    for (size_t i = 0; i < n; i++) {
        out[pos++] = payload[i];
    }
    /* The CRC covers the length byte through the payload (everything but the sync byte),
     * and goes high byte first. */
    uint16_t crc = chain_crc16(&out[1], pos - 1u);
    out[pos++] = (uint8_t)(crc >> 8);
    out[pos++] = (uint8_t)crc;
    return pos;
}

int chain_frame_parse(const uint8_t *buf, size_t len, struct chain_frame *f)
{
    if (len < 1u || buf[0] != CHAIN_SYNC) {
        return CHAIN_ERR_SYNC;
    }
    if (len < 2u) {
        return CHAIN_ERR_SHORT;
    }
    size_t body = (size_t)buf[1];
    if (body < CHAIN_MIN_LEN || body > CHAIN_MIN_LEN + CHAIN_MAX_PAYLOAD) {
        return CHAIN_ERR_LEN;
    }
    /* Sync, len, cmd, addr, payload (len - 2) and the two CRC bytes. */
    size_t total = body + CHAIN_OVERHEAD - CHAIN_MIN_LEN; /* sync, len and the two CRC bytes */
    if (len < total) {
        return CHAIN_ERR_SHORT;
    }
    /* body counts cmd, addr and payload; the CRC covers the length byte too and sits just after. */
    uint16_t crc = chain_crc16(&buf[1], body + 1u);

    uint16_t got = get_be16(&buf[body + 2u]);

    if (got != crc) {
        return CHAIN_ERR_CRC;
    }
    f->cmd = buf[2];
    f->addr = buf[3];
    f->payload = &buf[4];
    f->payload_len = body - CHAIN_MIN_LEN;
    return 0;
}

size_t chain_rec_encode(const struct chain_record *r, int with_shunt, uint8_t *out)
{
    size_t pos = 0;

    out[pos++] = r->addr;
    out[pos++] = r->seq;
    for (int i = 0; i < 4; i++) {
        put_be16(&out[pos], r->mv[i]);
        pos += 2u;
    }
    for (int i = 0; i < 2; i++) {
        put_be16(&out[pos], (uint16_t)r->ddegc[i]);
        pos += 2u;
    }
    out[pos++] = r->status;
    if (with_shunt) {
        put_be16(&out[pos], (uint16_t)r->pack_da);
        pos += 2u;
        put_be16(&out[pos], r->pack_10mv);
        pos += 2u;
    }
    return pos;
}

int chain_rec_decode(const uint8_t *buf, size_t len, struct chain_record *r)
{
    if (len == CHAIN_RECORD_LEN) {
        r->pack_da = 0;
        r->pack_10mv = 0;
    } else if (len == CHAIN_RECORD_SHUNT_LEN) {
        r->pack_da = (int16_t)get_be16(&buf[15]);
        r->pack_10mv = get_be16(&buf[17]);
    } else {
        return CHAIN_ERR_LEN;
    }
    r->addr = buf[0];
    r->seq = buf[1];
    for (int i = 0; i < 4; i++) {
        r->mv[i] = get_be16(&buf[2 + 2 * i]);
    }
    for (int i = 0; i < 2; i++) {
        r->ddegc[i] = (int16_t)get_be16(&buf[10 + 2 * i]);
    }
    r->status = buf[14];
    return 0;
}