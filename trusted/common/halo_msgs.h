/* HALO message payloads (spec section 3): fixed layouts, little-endian multi-byte fields.
 *
 * Every pack writes exactly the size in its comment and returns it; every unpack returns 0, or -1
 * when len is not the exact size (TRACE: 1 + 8 * count, count <= HALO_TRACE_MAX). SCI and
 * SCI_OUT only have header helpers: their sample and coded bytes follow the header unchanged.
 */
#ifndef HALO_MSGS_H
#define HALO_MSGS_H

#include <stddef.h>
#include <stdint.h>

#define HALO_T_SYNC 0x01u
#define HALO_T_HK 0x81u
#define HALO_T_SCI 0x10u
#define HALO_T_SCI_OUT 0x90u
#define HALO_T_CMD 0x20u
#define HALO_T_ACK 0xA0u
#define HALO_T_LOG 0xB0u
#define HALO_T_TRACE 0xB1u

#define HALO_OP_NOP 0u
#define HALO_OP_PARAM_SET 1u
#define HALO_OP_CAL 2u
#define HALO_OP_DUMP_LOG 3u
#define HALO_OP_TRACE 4u

#define HALO_STATUS_OK 0u
#define HALO_STATUS_BAD_OP 1u
#define HALO_STATUS_BAD_ARG 2u

#define HALO_KIND_SWITCH_IN 1u
#define HALO_KIND_SWITCH_OUT 2u
#define HALO_KIND_ISR_ENTER 3u
#define HALO_KIND_ISR_EXIT 4u
#define HALO_KIND_LOCK_WAIT 5u
#define HALO_KIND_LOCK_TAKE 6u
#define HALO_KIND_LOCK_GIVE 7u
#define HALO_KIND_MARK 8u

#define HALO_SYNC_LEN 2u
#define HALO_HK_LEN 21u
#define HALO_CMD_LEN 7u
#define HALO_ACK_LEN 5u
#define HALO_SCI_HDR_LEN 4u
#define HALO_SCI_OUT_HDR_LEN 8u
#define HALO_LOG_HDR_LEN 3u
#define HALO_LOG_TEXT_MAX 200u
#define HALO_TRACE_EVENT_LEN 8u
#define HALO_TRACE_MAX 64u
#define HALO_TRACE_MAX_LEN (1u + HALO_TRACE_EVENT_LEN * HALO_TRACE_MAX)
#define HALO_SCI_MAX 2048u
#define HALO_SCI_LEN (HALO_SCI_HDR_LEN + 2u * HALO_SCI_MAX)

struct halo_sync {
    uint16_t frame;
};

struct halo_hk {
    uint16_t frame;
    uint16_t meteo_seq;
    uint32_t meteo_t_ms;
    uint32_t pressure_pa;
    int16_t temp_cdeg;
    uint16_t meteo_chk;
    uint8_t tlm_backlog;
    uint16_t cmd_count;
    uint16_t param_crc;
};

struct halo_cmd {
    uint16_t id;
    uint8_t op;
    uint32_t arg;
};

struct halo_ack {
    uint16_t id;
    uint8_t status;
    uint16_t param_crc;
};

struct halo_sci_hdr {
    uint16_t block;
    uint16_t n;
};

struct halo_sci_out_hdr {
    uint16_t block;
    uint16_t n;
    uint32_t nbits;
};

struct halo_log_hdr {
    uint16_t part;
    uint8_t last;
};

struct halo_trace {
    uint8_t count;
};

struct halo_trace_event {
    uint32_t t_us;
    uint8_t kind;
    uint8_t thread;
    uint16_t arg;
};

/* CRC-16 over seq, t_ms, pressure_pa and temp_cdeg in HK order, little-endian (12 bytes). */
uint16_t halo_meteo_chk(uint16_t seq, uint32_t t_ms, uint32_t pressure_pa, int16_t temp_cdeg);

size_t halo_sync_pack(const struct halo_sync *m, uint8_t *out);
int halo_sync_unpack(const uint8_t *in, size_t len, struct halo_sync *m);
size_t halo_hk_pack(const struct halo_hk *m, uint8_t *out);
int halo_hk_unpack(const uint8_t *in, size_t len, struct halo_hk *m);
size_t halo_cmd_pack(const struct halo_cmd *m, uint8_t *out);
int halo_cmd_unpack(const uint8_t *in, size_t len, struct halo_cmd *m);
size_t halo_ack_pack(const struct halo_ack *m, uint8_t *out);
int halo_ack_unpack(const uint8_t *in, size_t len, struct halo_ack *m);
size_t halo_sci_hdr_pack(const struct halo_sci_hdr *m, uint8_t *out);
int halo_sci_hdr_unpack(const uint8_t *in, size_t len, struct halo_sci_hdr *m);
size_t halo_sci_out_hdr_pack(const struct halo_sci_out_hdr *m, uint8_t *out);
int halo_sci_out_hdr_unpack(const uint8_t *in, size_t len, struct halo_sci_out_hdr *m);
size_t halo_log_hdr_pack(const struct halo_log_hdr *m, uint8_t *out);
int halo_log_hdr_unpack(const uint8_t *in, size_t len, struct halo_log_hdr *m);
size_t halo_trace_pack(const struct halo_trace *m, uint8_t *out);
int halo_trace_unpack(const uint8_t *in, size_t len, struct halo_trace *m);
size_t halo_trace_event_pack(const struct halo_trace_event *e, uint8_t *out);
int halo_trace_event_unpack(const uint8_t *in, size_t len, struct halo_trace_event *e);

#endif