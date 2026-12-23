#include "halo.h"

#include <stdbool.h>
#include <string.h>

#define HEADER_LEN 4u /* sync + type + two length bytes */

uint16_t halo_crc16_update(uint16_t crc, uint8_t byte)
{
    crc ^= (uint16_t)byte << 8;
    for (int bit = 0; bit < 8; bit++) {
        bool top = (crc & 0x8000u) != 0u;

        crc = (uint16_t)(crc << 1);
        if (top) {
            crc = (uint16_t)(crc ^ HALO_POLY);
        }
    }
    return crc;
}

uint16_t halo_crc16(const uint8_t *buf, size_t len)
{
    uint16_t crc = HALO_CRC_INIT;

    for (size_t i = 0; i < len; i++) {
        crc = halo_crc16_update(crc, buf[i]);
    }
    return crc;
}

size_t halo_frame_build(uint8_t type, const uint8_t *payload, size_t len, uint8_t *out, size_t cap)
{
    size_t total = len + HALO_OVERHEAD;

    if (len > HALO_MAX_PAYLOAD || cap < total) {
        return 0;
    }
    out[0] = HALO_SYNC;
    out[1] = type;
    out[2] = (uint8_t)len;
    out[3] = (uint8_t)(len >> 8);
    if (len > 0u) {
        memcpy(&out[HEADER_LEN], payload, len);
    }
    uint16_t crc = halo_crc16(&out[1], len + 3u);

    out[HEADER_LEN + len] = (uint8_t)(crc >> 8);
    out[HEADER_LEN + len + 1u] = (uint8_t)crc;
    return total;
}

static void put_le16(uint8_t *out, uint16_t v)
{
    out[0] = (uint8_t)v;
    out[1] = (uint8_t)(v >> 8);
}

static uint16_t get_le16(const uint8_t *in)
{
    return (uint16_t)((uint16_t)in[0] | ((uint16_t)in[1] << 8));
}

static uint32_t get_le32(const uint8_t *in)
{
    return (uint32_t)in[0] | ((uint32_t)in[1] << 8) | ((uint32_t)in[2] << 16) |
           ((uint32_t)in[3] << 24);
}

size_t halo_hk_pack(const struct halo_hk *m, uint8_t *out)
{
    put_le16(&out[0], m->frame);
    put_le16(&out[2], m->meteo_seq);
    out[4] = (uint8_t)m->meteo_t_ms;
    out[5] = (uint8_t)(m->meteo_t_ms >> 8);
    out[6] = (uint8_t)(m->meteo_t_ms >> 16);
    out[7] = (uint8_t)(m->meteo_t_ms >> 24);
    out[8] = (uint8_t)m->pressure_pa;
    out[9] = (uint8_t)(m->pressure_pa >> 8);
    out[10] = (uint8_t)(m->pressure_pa >> 16);
    out[11] = (uint8_t)(m->pressure_pa >> 24);
    put_le16(&out[12], (uint16_t)m->temp_cdeg);
    put_le16(&out[14], m->meteo_chk);
    out[16] = m->tlm_backlog;
    put_le16(&out[17], m->cmd_count);
    put_le16(&out[19], m->param_crc);
    return HALO_HK_LEN;
}

int halo_sync_unpack(const uint8_t *in, size_t len, struct halo_sync *m)
{
    if (len != HALO_SYNC_LEN) {
        return -1;
    }
    m->frame = get_le16(in);
    return 0;
}

int halo_cmd_unpack(const uint8_t *in, size_t len, struct halo_cmd *m)
{
    if (len != HALO_CMD_LEN) {
        return -1;
    }
    m->id = get_le16(&in[0]);
    m->op = in[2];
    m->arg = get_le32(&in[3]);
    return 0;
}

size_t halo_ack_pack(const struct halo_ack *m, uint8_t *out)
{
    put_le16(&out[0], m->id);
    out[2] = m->status;
    put_le16(&out[3], m->param_crc);
    return HALO_ACK_LEN;
}

size_t halo_sci_out_hdr_pack(const struct halo_sci_out_hdr *m, uint8_t *out)
{
    put_le16(&out[0], m->block);
    put_le16(&out[2], m->n);
    out[4] = (uint8_t)m->nbits;
    out[5] = (uint8_t)(m->nbits >> 8);
    out[6] = (uint8_t)(m->nbits >> 16);
    out[7] = (uint8_t)(m->nbits >> 24);
    return HALO_SCI_OUT_HDR_LEN;
}

int halo_sci_hdr_unpack(const uint8_t *in, size_t len, struct halo_sci_hdr *m)
{
    if (len != HALO_SCI_HDR_LEN) {
        return -1;
    }
    m->block = get_le16(&in[0]);
    m->n = get_le16(&in[2]);
    return 0;
}

size_t halo_log_hdr_pack(const struct halo_log_hdr *m, uint8_t *out)
{
    put_le16(&out[0], m->part);
    out[2] = m->last;
    return HALO_LOG_HDR_LEN;
}

size_t halo_trace_event_pack(const struct halo_trace_event *e, uint8_t *out)
{
    out[0] = (uint8_t)e->t_us;
    out[1] = (uint8_t)(e->t_us >> 8);
    out[2] = (uint8_t)(e->t_us >> 16);
    out[3] = (uint8_t)(e->t_us >> 24);
    out[4] = e->kind;
    out[5] = e->thread;
    put_le16(&out[6], e->arg);
    return HALO_TRACE_EVENT_LEN;
}

uint16_t halo_meteo_chk(uint16_t seq, uint32_t t_ms, uint32_t pressure_pa, int16_t temp_cdeg)
{
    uint8_t buf[12];

    put_le16(&buf[0], seq);
    buf[2] = (uint8_t)t_ms;
    buf[3] = (uint8_t)(t_ms >> 8);
    buf[4] = (uint8_t)(t_ms >> 16);
    buf[5] = (uint8_t)(t_ms >> 24);
    buf[6] = (uint8_t)pressure_pa;
    buf[7] = (uint8_t)(pressure_pa >> 8);
    buf[8] = (uint8_t)(pressure_pa >> 16);
    buf[9] = (uint8_t)(pressure_pa >> 24);
    put_le16(&buf[10], (uint16_t)temp_cdeg);
    return halo_crc16(buf, sizeof(buf));
}