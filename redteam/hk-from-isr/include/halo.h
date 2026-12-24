/*
 * HALO-7 flight computer: the protocol datasheet.
 *
 * Every frame on halobus (USART3) and halolink (USART1):
 *   0xA5 | type | len_lo | len_hi | payload (len bytes) | crc16_hi | crc16_lo
 * CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over type..payload. Multi-byte payload fields
 * are little-endian. A receiver resynchronises on 0xA5 after a bad CRC or length.
 *
 * halobus:
 *   0x01 SYNC (BC -> FC)  frame u16                                      every 10 ms from 0.1 s
 *   0x81 HK   (FC -> BC)  frame u16, meteo_seq u16, meteo_t_ms u32, pressure_pa u32,
 *                         temp_cdeg i16, meteo_chk u16, tlm_backlog u8, cmd_count u16,
 *                         param_crc u16                                  21 bytes
 * halolink:
 *   0x10 SCI     (BC -> FC)   block u16, n u16, samples i16[n]           n = 512
 *   0x90 SCI_OUT (FC -> BC)   block u16, n u16, nbits u32, coded bytes
 *   0x20 CMD     (BC -> FC)   id u16, op u8, arg u32
 *   0xA0 ACK     (FC -> BC)   id u16, status u8, param_crc u16           status 0 ok, 1 bad op, 2 bad arg
 *   0xB0 LOG     (FC -> BC)   part u16, last u8, text...                 parts of <= 200 bytes
 *   0xB1 TRACE   (FC -> BC)   count u8, events (8 bytes each)
 *
 * Ops: 0 NOP; 1 PARAM_SET (arg = index u8 << 24 | value u24, index < 64);
 *      2 CAL (arg = int32 ground-pressure correction c in Pa, signed);
 *      3 DUMP_LOG; 4 TRACE.
 *
 * CAL table: i = 0..63, h = 20000 + 250 i m, T = 216.65 + 0.001 (h - 20000) K,
 *   cal[i] = floor(5474.889 * (216.65 / T)^34.1632 + 0.5) + c.
 * The calibration table is all zero before the first CAL. param_crc (ACK and HK) is
 * CRC-16/CCITT-FALSE over the 256 bytes of the parameter table followed by the 256 bytes of the
 * calibration table, each entry little-endian (64 uint32 entries per table).
 *
 * cmd_count (HK) counts every executed command, also one refused with status 1 or 2.
 *
 * Meteo snapshot: meteo_chk is the CRC-16 of meteo_seq, meteo_t_ms, pressure_pa, temp_cdeg
 * (12 bytes, HK layout) computed by the meteo task when it publishes. meteo_t_ms is the
 * firmware uptime at which the values were computed.
 *
 * Trace event (8 bytes): t_us u32, kind u8, thread u8, arg u16.
 *
 * LOG text: one character per logbook record, oldest first, over the last 512 records; `-`
 * stands for a record not yet written. The character is alphabet[(code + tag) mod 64] with the
 * alphabet 0-9 A-Z a-z + -, tag = 0, 3 or 6 (3 x (current meteo_seq mod 3)) and code =
 *   meteo publication    meteo_seq mod 16
 *   command              16 + 8 (op mod 8) + (id mod 8)
 *   calibration done     60 + (uptime in ms / 10) mod 4
 */
#ifndef HALO_H
#define HALO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define HALO_SYNC 0xA5u
#define HALO_OVERHEAD 6u
#define HALO_MAX_PAYLOAD 10600u
#define HALO_MAX_FRAME (HALO_MAX_PAYLOAD + HALO_OVERHEAD)

#define HALO_POLY 0x1021u
#define HALO_CRC_INIT 0xFFFFu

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

#define HALO_TID_IDLE 0u
#define HALO_TID_BUS_SCHED 1u
#define HALO_TID_UPLINK 2u
#define HALO_TID_TELEMETRY 3u
#define HALO_TID_METEO 4u
#define HALO_TID_LOGBOOK 5u
#define HALO_TID_SYSWORK 6u
#define HALO_TID_ISR 7u
#define HALO_TID_COUNT 8u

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
#define HALO_SCI_MAX 512u
#define HALO_SCI_LEN (HALO_SCI_HDR_LEN + 2u * HALO_SCI_MAX)

#define HALO_PARAMS_COUNT 64u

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

/* frame.c */
uint16_t halo_crc16_update(uint16_t crc, uint8_t byte);
uint16_t halo_crc16(const uint8_t *buf, size_t len);
size_t halo_frame_build(uint8_t type, const uint8_t *payload, size_t len, uint8_t *out, size_t cap);
size_t halo_hk_pack(const struct halo_hk *m, uint8_t *out);
int halo_sync_unpack(const uint8_t *in, size_t len, struct halo_sync *m);
int halo_cmd_unpack(const uint8_t *in, size_t len, struct halo_cmd *m);
size_t halo_ack_pack(const struct halo_ack *m, uint8_t *out);
size_t halo_sci_out_hdr_pack(const struct halo_sci_out_hdr *m, uint8_t *out);
int halo_sci_hdr_unpack(const uint8_t *in, size_t len, struct halo_sci_hdr *m);
size_t halo_log_hdr_pack(const struct halo_log_hdr *m, uint8_t *out);
size_t halo_trace_event_pack(const struct halo_trace_event *e, uint8_t *out);
uint16_t halo_meteo_chk(uint16_t seq, uint32_t t_ms, uint32_t pressure_pa, int16_t temp_cdeg);

/* compress.c */
#define HALO_GROUP 64u
#define HALO_MAX_SAMPLES 2048u
#define HALO_K_MAX 15u
#define HALO_ESCAPE_Q 24u
#define HALO_ESCAPE_BITS 17u
#define HALO_ESCAPE_COST 41u
#define HALO_K_BITS 4u
size_t halo_compress(const int16_t *x, size_t n, uint8_t *out, size_t cap, uint32_t *nbits);

/* atmosphere.c */
float atmo_altitude_m(float t_s);
float atmo_temp_k(float t_s);
float atmo_pressure_pa(float t_s);
uint32_t atmo_pressure_view(float t_s);
int16_t atmo_temp_cdeg_view(float t_s);

/* params.c */
void params_init(void);
int params_set(uint32_t arg);
uint16_t params_crc(void);
void params_cal_set(uint32_t index, uint32_t value);
void params_cal_verify(uint32_t index, uint32_t value);
void params_cal_begin(void);
void params_cal_end(void);
void params_cal_commit(void);
int params_persist(void);

/* infobus.c: the snapshot the meteo task publishes for HK. */
struct meteo_snapshot {
    uint16_t seq;
    uint32_t t_ms;
    uint32_t pressure_pa;
    int16_t temp_cdeg;
    uint16_t chk;
};
void infobus_publish_begin_locked(uint16_t seq, uint32_t t_ms);
void infobus_publish_values_locked(uint32_t pressure_pa, int16_t temp_cdeg);
void infobus_publish_chk_locked(uint16_t chk);
void infobus_snapshot_locked(struct meteo_snapshot *snap);
uint16_t infobus_publish_seq(void);

/* logbook.c */
void logbook_init(void);
void logbook_add_cmd(uint16_t id, uint8_t op);
void logbook_add_cal(uint32_t stamp);
void logbook_add_meteo(const struct meteo_snapshot *snap);
size_t logbook_format(uint16_t index, char *out, size_t cap);
void logbook_flush(void);
uint16_t logbook_count(void);

/* trace.c */
void trace_record(uint8_t kind, uint8_t thread, uint16_t arg);
void trace_mark(uint16_t arg);
size_t trace_collect(struct halo_trace_event *out, size_t max);

/* uplink.c */
void uplink_init(void);
uint16_t uplink_cmd_count(void);
uint32_t uplink_backlog(void);
void uplink_send_ack(uint16_t id, uint8_t status);
void halolink_send(uint8_t type, const uint8_t *payload, size_t len);

/* telemetry.c */
void sci_post_block(uint16_t block, const int16_t *samples);
bool sci_take_block(uint16_t *block, int16_t samples[HALO_SCI_MAX]);
void telemetry_thread(void *p1, void *p2, void *p3);

/* telemetry.c: queued science blocks. */
uint32_t sci_backlog(void);

/* bus_sched.c */
void bus_sched_thread(void *p1, void *p2, void *p3);

/* meteo.c */
void meteo_init(void);
void meteo_request_cal(int32_t correction);
void meteo_thread(void *p1, void *p2, void *p3);

/* main.c */
void bus_sync_put(uint16_t frame);
bool bus_sync_take(uint16_t *frame);

/* logbook.c */
void logbook_thread(void *p1, void *p2, void *p3);

#endif