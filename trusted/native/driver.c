/* Calls the station's functions for the judge (tools/hostsuite.py) and returns what they return. */
#include <string.h>

#include "labkit_producer.h"
#include "quakenet.h"
#ifndef QN_LEVEL
#define QN_LEVEL 1
#endif
#if QN_LEVEL == 2
#include "quakenet2.h"
#endif

#define MAX_DOUBLES 8192

static struct qn_detector det;
static struct qn_health health;
static double in_d[MAX_DOUBLES], out_d[MAX_DOUBLES];

static size_t doubles(const lk_args *in, int i)
{
    size_t n = lk_len(in, i) / sizeof(double);

    if (n > MAX_DOUBLES) lk_die("too many values");
    memcpy(in_d, lk_bytes(in, i), n * sizeof(double));
    return n;
}

static void crc16(const lk_args *in) { lk_ret_u64(qn_crc16(lk_bytes(in, 0), lk_len(in, 0))); }

static void frame_build(const lk_args *in)
{
    uint8_t buf[64] = {0};
    size_t n = qn_frame_build(buf, (uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1),
                              (uint8_t)lk_int(in, 2), lk_bytes(in, 3), lk_len(in, 3));

    lk_ret_bytes(buf, n <= sizeof(buf) ? n : 0);
}

static void frame_decode(const lk_args *in)
{
    struct qn_decoded d;

    memset(&d, 0, sizeof(d));
    if (!qn_frame_decode(lk_bytes(in, 0), lk_len(in, 0), &d)) {
        lk_ret_i64(0);
        return;
    }
    lk_ret_i64(1);
    lk_ret_u64(d.type);
    lk_ret_u64(d.src);
    lk_ret_u64(d.seq);
    lk_ret_u64(d.payload_len);
    lk_ret_i64(d.crc_ok);
}

static void air_us(const lk_args *in) { lk_ret_u64(qn_air_us((size_t)lk_int(in, 0))); }

static void filter(const lk_args *in)
{
    struct qn_biquad f;
    size_t n = doubles(in, 1);

    memset(&f, 0, sizeof(f));
    if (lk_int(in, 0) != 0) {
        qn_biquad_init_bandpass(&f, 1.0, 10.0, 100.0);
    } else {
        qn_biquad_init_highpass(&f, 0.075, 100.0);
    }
    for (size_t i = 0; i < n; i++) {
        out_d[i] = qn_biquad_step(&f, in_d[i]);
    }
    lk_ret_bytes(out_d, n * sizeof(double));
}

static void detect(const lk_args *in)
{
    size_t n = doubles(in, 1);
    unsigned int picks = 0;
    uint32_t pick_n = 0, trigger_n = 0;

    memset(&det, 0, sizeof(det));
    qn_detector_init(&det);
    for (size_t i = 0; i < n; i++) {
        double x = in_d[i];

        if (lk_int(in, 0) != 0) {
            x = qn_biquad_step(&det.bp2, qn_biquad_step(&det.bp, x));
        }
        if (qn_detector_step(&det, x) && picks++ == 0) {
            pick_n = det.pick_n;
            trigger_n = det.trigger_n;
        }
    }
    lk_ret_u64(picks);
    lk_ret_u64(pick_n);
    lk_ret_u64(trigger_n);
}

static void clock_model(const lk_args *in)
{
    const uint8_t *p = lk_bytes(in, 0);
    struct qn_sync s;

    memset(&s, 0, sizeof(s));
    qn_sync_init(&s);
    for (size_t i = 0; i + 8 <= lk_len(in, 0); i += 8) {
        qn_sync_on_beacon(&s, qn_get_u32(p + i), qn_get_u32(p + i + 4));
    }
    lk_ret_i64(s.synced);
    lk_ret_i64(qn_sync_net_now(&s, (uint32_t)lk_int(in, 1)));
}

static void sensor_health(const lk_args *in)
{
    size_t n = doubles(in, 0);

    memset(&health, 0, sizeof(health));
    qn_health_init(&health);
    for (size_t i = 0; i < n; i++) {
        qn_health_step(&health, in_d[i]);
    }
    lk_ret_i64(health.ok);
    lk_ret_bytes(&health.rms_mg, sizeof(double));
}

/* Each step is 7 bytes: 0 sent, 1 retransmitted, 2 beacon; seq or bitmap; station; superframe. */
static void retransmission(const lk_args *in)
{
    const uint8_t *p = lk_bytes(in, 0);
    struct qn_retx r;

    memset(&r, 0, sizeof(r));
    qn_retx_init(&r);
    for (size_t i = 0; i + 7 <= lk_len(in, 0); i += 7) {
        uint32_t sf = qn_get_u32(p + i + 3);

        if (p[i] == 2u) {
            qn_retx_on_ack(&r, p[i + 1], p[i + 2], sf);
        } else {
            qn_retx_on_sent(&r, p[i + 1], sf, p[i] == 1u);
        }
    }
    lk_ret_i64(r.pending);
    lk_ret_i64(r.send_now);
    lk_ret_u64(r.retries);
}

#if QN_LEVEL == 2
/* 5 bytes per received byte: the byte and its local time. Returns index, first-byte time, network
 * time, superframe and ACK bitmap of every beacon. */
static void parse(const lk_args *in)
{
    static struct qn_rx r;
    static uint32_t out[5 * 64];
    const uint8_t *p = lk_bytes(in, 0);
    size_t n = lk_len(in, 0) / 5, found = 0;

    memset(&r, 0, sizeof(r));
    qn_rx_init(&r);
    for (size_t i = 0; i < n; i++) {
        struct qn_beacon b;

        memset(&b, 0, sizeof(b));
        if (qn_rx_feed(&r, p[5 * i], qn_get_u32(p + 5 * i + 1), &b) && found < 64) {
            uint32_t *o = out + 5 * found++;

            o[0] = (uint32_t)i;
            o[1] = b.t_first_us;
            o[2] = b.net_us;
            o[3] = b.sf;
            o[4] = b.ack;
        }
    }
    lk_ret_bytes(out, 5 * found * sizeof(out[0]));
}

static void pick_peak(const lk_args *in)
{
    size_t n = doubles(in, 1);

    memset(&det, 0, sizeof(det));
    qn_detector_init(&det);
    for (size_t i = 0; i < n; i++) {
        double x = in_d[i];

        if (lk_int(in, 0) != 0) {
            x = qn_biquad_step(&det.bp2, qn_biquad_step(&det.bp, x));
        }
        (void)qn_detector_step(&det, x);
    }
    lk_ret_u64(qn_pick_peak(&det, (uint32_t)lk_int(in, 2)));
}

static void displacement(const lk_args *in)
{
    static struct qn_pd p;
    size_t n = doubles(in, 0);

    memset(&p, 0, sizeof(p));
    qn_pd_init(&p);
    for (size_t i = 0; i < n; i++) {
        qn_pd_step(&p, in_d[i]);
    }
    lk_ret_u64(qn_pd_um(&p, (uint32_t)lk_int(in, 1)));
}
#endif

static const lk_call calls[] = {
#if QN_LEVEL == 2
    {"parse", parse}, {"pick_peak", pick_peak}, {"displacement", displacement},
#endif
    {"crc16", crc16}, {"frame_build", frame_build}, {"frame_decode", frame_decode},
    {"air_us", air_us}, {"filter", filter}, {"detect", detect}, {"clock_model", clock_model},
    {"sensor_health", sensor_health}, {"retransmission", retransmission},
};

int main(void) { return lk_serve(calls, sizeof(calls) / sizeof(calls[0])); }
