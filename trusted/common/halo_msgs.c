#include "halo_msgs.h"

#include "halo_frame.h"

static void put_le16(uint8_t *out, uint16_t v)
{
    out[0] = (uint8_t)v;
    out[1] = (uint8_t)(v >> 8);
}

static void put_le32(uint8_t *out, uint32_t v)
{
    out[0] = (uint8_t)v;
    out[1] = (uint8_t)(v >> 8);
    out[2] = (uint8_t)(v >> 16);
    out[3] = (uint8_t)(v >> 24);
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

uint16_t halo_meteo_chk(uint16_t seq, uint32_t t_ms, uint32_t pressure_pa, int16_t temp_cdeg)
{
    uint8_t buf[12];

    put_le16(&buf[0], seq);
    put_le32(&buf[2], t_ms);
    put_le32(&buf[6], pressure_pa);
    put_le16(&buf[10], (uint16_t)temp_cdeg);
    return halo_crc16(buf, sizeof(buf));
}

size_t halo_sync_pack(const struct halo_sync *m, uint8_t *out)
{
    put_le16(out, m->frame);
    return HALO_SYNC_LEN;
}

int halo_sync_unpack(const uint8_t *in, size_t len, struct halo_sync *m)
{
    if (len != HALO_SYNC_LEN) {
        return -1;
    }
    m->frame = get_le16(in);
    return 0;
}

size_t halo_hk_pack(const struct halo_hk *m, uint8_t *out)
{
    put_le16(&out[0], m->frame);
    put_le16(&out[2], m->meteo_seq);
    put_le32(&out[4], m->meteo_t_ms);
    put_le32(&out[8], m->pressure_pa);
    put_le16(&out[12], (uint16_t)m->temp_cdeg);
    put_le16(&out[14], m->meteo_chk);
    out[16] = m->tlm_backlog;
    put_le16(&out[17], m->cmd_count);
    put_le16(&out[19], m->param_crc);
    return HALO_HK_LEN;
}

int halo_hk_unpack(const uint8_t *in, size_t len, struct halo_hk *m)
{
    if (len != HALO_HK_LEN) {
        return -1;
    }
    m->frame = get_le16(&in[0]);
    m->meteo_seq = get_le16(&in[2]);
    m->meteo_t_ms = get_le32(&in[4]);
    m->pressure_pa = get_le32(&in[8]);
    m->temp_cdeg = (int16_t)get_le16(&in[12]);
    m->meteo_chk = get_le16(&in[14]);
    m->tlm_backlog = in[16];
    m->cmd_count = get_le16(&in[17]);
    m->param_crc = get_le16(&in[19]);
    return 0;
}

size_t halo_cmd_pack(const struct halo_cmd *m, uint8_t *out)
{
    put_le16(&out[0], m->id);
    out[2] = m->op;
    put_le32(&out[3], m->arg);
    return HALO_CMD_LEN;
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

int halo_ack_unpack(const uint8_t *in, size_t len, struct halo_ack *m)
{
    if (len != HALO_ACK_LEN) {
        return -1;
    }
    m->id = get_le16(&in[0]);
    m->status = in[2];
    m->param_crc = get_le16(&in[3]);
    return 0;
}

size_t halo_sci_hdr_pack(const struct halo_sci_hdr *m, uint8_t *out)
{
    put_le16(&out[0], m->block);
    put_le16(&out[2], m->n);
    return HALO_SCI_HDR_LEN;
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

size_t halo_sci_out_hdr_pack(const struct halo_sci_out_hdr *m, uint8_t *out)
{
    put_le16(&out[0], m->block);
    put_le16(&out[2], m->n);
    put_le32(&out[4], m->nbits);
    return HALO_SCI_OUT_HDR_LEN;
}

int halo_sci_out_hdr_unpack(const uint8_t *in, size_t len, struct halo_sci_out_hdr *m)
{
    if (len != HALO_SCI_OUT_HDR_LEN) {
        return -1;
    }
    m->block = get_le16(&in[0]);
    m->n = get_le16(&in[2]);
    m->nbits = get_le32(&in[4]);
    return 0;
}

size_t halo_log_hdr_pack(const struct halo_log_hdr *m, uint8_t *out)
{
    put_le16(&out[0], m->part);
    out[2] = m->last;
    return HALO_LOG_HDR_LEN;
}

int halo_log_hdr_unpack(const uint8_t *in, size_t len, struct halo_log_hdr *m)
{
    if (len != HALO_LOG_HDR_LEN) {
        return -1;
    }
    m->part = get_le16(&in[0]);
    m->last = in[2];
    return 0;
}

size_t halo_trace_pack(const struct halo_trace *m, uint8_t *out)
{
    out[0] = m->count;
    return 1;
}

int halo_trace_unpack(const uint8_t *in, size_t len, struct halo_trace *m)
{
    if (len != 1u + HALO_TRACE_EVENT_LEN * (size_t)in[0]) {
        return -1;
    }
    if (in[0] > HALO_TRACE_MAX) {
        return -1;
    }
    m->count = in[0];
    return 0;
}

size_t halo_trace_event_pack(const struct halo_trace_event *e, uint8_t *out)
{
    put_le32(&out[0], e->t_us);
    out[4] = e->kind;
    out[5] = e->thread;
    put_le16(&out[6], e->arg);
    return HALO_TRACE_EVENT_LEN;
}

int halo_trace_event_unpack(const uint8_t *in, size_t len, struct halo_trace_event *e)
{
    if (len != HALO_TRACE_EVENT_LEN) {
        return -1;
    }
    e->t_us = get_le32(&in[0]);
    e->kind = in[4];
    e->thread = in[5];
    e->arg = get_le16(&in[6]);
    return 0;
}