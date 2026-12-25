/* QuakeNet station datasheet (docs/SCENARIO.md sections 3, 4 and 6).
 *
 * Radio frame: 0x7E | len | type | src | seq | payload | crc16 (high byte first), CRC-16/
 * CCITT-FALSE (poly 0x1021, init 0xFFFF) over len..payload; a frame is at most 24 bytes.
 * TDMA superframe of 200 ms aligned to network time 0: slot 0 beacon (n7), slots 1..6
 * stations, slot 7 centre, 20 ms guard. The first frame of a slot starts at most 5.4 ms after
 * it: 20 ms less the air time of the longest station frame, the HEARTBEAT of 14 bytes.
 *
 * C11, no Zephyr, no allocation, no libm. Host-testable.
 */
#ifndef QUAKENET_H
#define QUAKENET_H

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

/* TDMA superframe (section 3). */
#define QN_SUPERFRAME_US 200000u
#define QN_SLOT_US 20000u
#define QN_GUARD_US 20000u
#define QN_SLOT_LEAD_US 2000u
#define QN_SLOT_TAIL_US 2000u

/* Role word at 0x080FC000: bits 0..7 role (7 n7, 0 centre, k station k), bits 8..15 the
 * station id (test stations); the station board's role word gives its id in bits 0..7. */
#define QN_ROLE_WORD_ADDR 0x080FC000u
#define QN_ROLE_ID_SHIFT 8u
#define QN_ROLE_ID_MASK 0xFFu

/* QnAccel at 0x50001000, level IRQ on NVIC line 62, 32-sample FIFO, 10 ms tick. */
#define QN_ACCEL_BASE 0x50001000u
#define QN_ACCEL_CTRL 0x00u
#define QN_ACCEL_X 0x04u
#define QN_ACCEL_Y 0x08u
#define QN_ACCEL_Z 0x0Cu
#define QN_ACCEL_COUNT 0x14u
#define QN_ACCEL_PERIOD 0x18u
#define QN_ACCEL_IRQ 62

/* Stations (section 2): flat local km, x east, y north. */
#define QN_STATION_COUNT 6u
#define QN_RATE_HZ 100u
#define QN_ONE_G 1000u /* mg */

/* Filters (section 6): 1-10 Hz band-pass and 0.075 Hz high-pass biquads at 100 Hz,
 * computed by qn_biquad_init_bandpass/qn_biquad_init_highpass [b0, b1, b2, a1, a2] with a0 = 1. */

/* STA/LTA (section 6): STA 0.5 s, LTA 10 s on the 1-10 Hz band-passed Z; trigger at 4.0,
 * re-arm below 1.5; the core pick is the trigger time minus the STA group delay. */
#define QN_STA_SAMPLES 50u
#define QN_LTA_SAMPLES 1000u
#define QN_TRIGGER_RATIO 4.0
#define QN_REARM_RATIO 1.5
#define QN_STA_GROUP_DELAY_SAMPLES 25u /* (0.5 s - 1 sample) / 2 */

/* Health (section 6): flat-line when the Z RMS is below 0.05 mg over 5 s. */
#define QN_HEALTH_WINDOW_SAMPLES 500u
#define QN_HEALTH_RMS_MG 0.05

/* Heartbeat every 10th superframe (2 s); ACK bit k = the frame of station k in the
 * previous superframe arrived intact; at most 3 retransmissions. */
#define QN_HEARTBEAT_EVERY_SF 10u
#define QN_MAX_RETRANSMITS 3u

/* Frame format: 0x7E | len | type | src | seq | payload | crc16. len counts type..payload. */
struct qn_frame_hdr {
    uint8_t len;
    uint8_t type;
    uint8_t src;
    uint8_t seq;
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

static inline size_t qn_frame_build(uint8_t *dst, uint8_t type, uint8_t src, uint8_t seq,
                                    const uint8_t *payload, size_t payload_len)
{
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
    uint16_t crc = qn_crc16(&dst[1], 4u + payload_len);

    dst[5 + payload_len] = (uint8_t)(crc >> 8);
    dst[6 + payload_len] = (uint8_t)(crc & 0xFFu);
    return 7u + payload_len;
}

struct qn_decoded {
    uint8_t type;
    uint8_t src;
    uint8_t seq;
    uint8_t payload_len;
    bool crc_ok;
};

static inline bool qn_frame_decode(const uint8_t *buf, size_t n, struct qn_decoded *out)
{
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
    uint16_t got = (uint16_t)(((uint16_t)buf[5 + out->payload_len] << 8) |
                              (uint16_t)buf[6 + out->payload_len]);
    out->crc_ok = got == qn_crc16(buf + 1, 4u + out->payload_len);
    return true;
}

static inline uint32_t qn_air_us(size_t bytes)
{
    return (uint32_t)bytes * QN_AIR_US_PER_BYTE;
}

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

/* The core station's logic: biquad, STA/LTA detector, network-clock sync, flat-line health
 * and slot retransmission state. No Zephyr here so the host tests can link it. */

struct qn_biquad {
    double b0, b1, b2, a1, a2;
    double z1, z2;
};

struct qn_detector {
    struct qn_biquad bp;
    struct qn_biquad bp2; /* second band-pass section (the signal is filtered through bp,
                           * then bp2) */
    double sta_energy[QN_STA_SAMPLES];
    double lta_energy[QN_LTA_SAMPLES];
    uint32_t sta_head, lta_head;
    double sta_sum, lta_sum;
    uint32_t n; /* samples seen; after n++ for the current sample its index is n - 1 */
    bool triggered;
    bool armed;
    uint32_t trigger_n; /* index of the first sample of the confirmed trigger (pending_n) */
    uint32_t pick_n;    /* index of the pick (trigger_n - QN_STA_GROUP_DELAY_SAMPLES) */
    bool pick_valid;
    bool pending;       /* a ratio >= 4 crossing waiting for confirmation */
    uint32_t pending_n; /* sample index of that first crossing */
};

struct qn_sync {
    int64_t offset_us;       /* net = local + offset, at anchor_local_us */
    int64_t drift_ppm_x1000; /* drift in thousandths of a ppm: microseconds of offset change
                              * per 1e9 us of local time. A slope b (us per us) is stored as
                              * b * 1e9; a crystal 180 ppm fast gives b = -180e-6 = -180000 */
    uint32_t anchor_local_us;
    uint32_t beacons;        /* beacons in the current regression (last 8) */
    int64_t last_off_us[8];
    uint32_t last_local_us[8];
    uint32_t head;
    bool synced;             /* at least one beacon has arrived */
    uint32_t last_beacon_local_us;
    uint32_t last_beacon_net_us;
};

struct qn_health {
    double z[QN_HEALTH_WINDOW_SAMPLES];
    double sum, sum2;
    uint32_t head;
    uint32_t n;
    double rms_mg; /* deviation RMS over the window (RMS of z - mean) */
    bool ok;
};

struct qn_retx {
    bool pending;      /* a frame is unacknowledged */
    uint8_t retries;   /* retransmissions done */
    uint32_t pending_sf; /* superframe of the last transmission */
    uint8_t seq;       /* sequence number the retransmission repeats */
    bool send_now;     /* the next owned slot sends a retransmission */
};

void qn_biquad_init_bandpass(struct qn_biquad *f, double lo, double hi, double rate);
void qn_biquad_init_highpass(struct qn_biquad *f, double fc, double rate);
double qn_biquad_step(struct qn_biquad *f, double x);

void qn_detector_init(struct qn_detector *d);
/* Feed one band-passed Z sample (mg); returns true when a pick is produced. */
bool qn_detector_step(struct qn_detector *d, double z_bandpassed_mg);

void qn_sync_init(struct qn_sync *s);
void qn_sync_on_beacon(struct qn_sync *s, uint32_t local_rx_us, uint32_t net_us);
int64_t qn_sync_net_now(const struct qn_sync *s, uint32_t local_us);

void qn_health_init(struct qn_health *h);
void qn_health_step(struct qn_health *h, double z_mg);

void qn_retx_init(struct qn_retx *r);
/* An ACK bitmap for the station arrived in the beacon of superframe ``sf``. */
void qn_retx_on_ack(struct qn_retx *r, uint8_t ack_bitmap, uint8_t station_id, uint32_t sf);
void qn_retx_on_sent(struct qn_retx *r, uint8_t seq, uint32_t sf, bool is_retransmit);

#endif
