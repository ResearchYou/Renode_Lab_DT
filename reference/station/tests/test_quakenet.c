/* QuakeNet station host tests (docs/SCENARIO.md section 6's native gate):
 * CRC vectors, frame round trips, biquad step responses, STA/LTA on a synthetic step,
 * network-clock sync and holdover, flat-line health and ACK-driven retransmission. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "quakenet.h"

static int failures;
static int checks;

static void check(int cond, const char *what)
{
    checks++;
    if (!cond) {
        failures++;
        printf("FAIL %s\n", what);
    }
}

static void check_close(double got, double want, double tol, const char *what)
{
    checks++;
    if (!(fabs(got - want) <= tol)) {
        failures++;
        printf("FAIL %s: got %.6f want %.6f (+-%.6f)\n", what, got, want, tol);
    }
}

static void test_crc_vectors(void)
{
    static const uint8_t vec[] = "123456789";

    check(qn_crc16(vec, 9) == 0x29B1u, "CRC-16/CCITT-FALSE of 123456789 is 0x29B1");
    check(qn_crc16(vec, 0) == 0xFFFFu, "CRC of the empty message is the init 0xFFFF");
    static const uint8_t zero[] = {0x00};
    check(qn_crc16(zero, 1) == 0xE1F0u, "CRC of one zero byte is 0xE1F0");
}

static void test_frame_round_trip(void)
{
    uint8_t payload[7] = {0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70};
    uint8_t frame[QN_MAX_FRAME];
    struct qn_decoded d;
    size_t n = qn_frame_build(frame, QN_TYPE_HEARTBEAT, 3, 9, payload, sizeof(payload));

    check(n == 14, "a 7-byte payload frame is 14 bytes");
    check(frame[0] == 0x7Eu && frame[1] == 10 && frame[2] == QN_TYPE_HEARTBEAT && frame[3] == 3 &&
              frame[4] == 9,
          "header layout len/type/src/seq");
    check(qn_frame_decode(frame, n, &d), "a built frame decodes");
    check(d.crc_ok && d.type == QN_TYPE_HEARTBEAT && d.src == 3 && d.seq == 9 &&
              d.payload_len == 7,
          "decoded fields match");
    frame[n - 1] ^= 0x01;
    check(qn_frame_decode(frame, n, &d) && !d.crc_ok, "a flipped CRC bit is detected");
    check(!qn_frame_decode(frame, n - 1, &d), "a short frame is rejected");
    check(qn_frame_build(frame, QN_TYPE_PICK, 1, 0, payload, QN_MAX_PAYLOAD + 1) == 0,
          "payload beyond the frame limit is rejected");
    /* a PICK is 13 bytes: 7 + 6 */
    uint8_t pick_payload[QN_PICK_LEN];

    qn_put_u32(pick_payload, 123456u);
    qn_put_u16(pick_payload + 4, 4000u);
    n = qn_frame_build(frame, QN_TYPE_PICK, 4, 4, pick_payload, QN_PICK_LEN);
    check(n == 13, "a PICK is 13 bytes and fits the 15-byte slot limit");
    check(qn_frame_decode(frame, n, &d) && d.crc_ok && d.payload_len == 6 &&
              qn_get_u32(frame + 5) == 123456u && qn_get_u16(frame + 9) == 4000u,
          "PICK payload round trip");
    check(qn_air_us(n) <= QN_SLOT_US - 2u * QN_SLOT_LEAD_US, "13 bytes fit inside a slot");
}

static void test_biquad_step_responses(void)
{
    struct qn_biquad hp, bp;
    double y;

    /* high-pass 0.075 Hz at 100 Hz: DC is removed, steady state of a constant is 0 */
    qn_biquad_init_highpass(&hp, 0.075, 100.0);
    for (int i = 0; i < 100; i++) {
        y = qn_biquad_step(&hp, 1.0);
    }
    for (int i = 0; i < 5000; i++) {
        y = qn_biquad_step(&hp, 1.0);
    }
    check_close(y, 0.0, 1e-6, "high-pass steady state of a 1 g step is 0");
    /* DC gain of the 1-10 Hz band-pass is 0, and a 1 Hz sine (at the band edge) passes at
     * about half (RBJ band-pass at f0 = sqrt(1*10): 1 Hz is 0.5 octave below f0) */
    qn_biquad_init_bandpass(&bp, 1.0, 10.0, 100.0);
    for (int i = 0; i < 1000; i++) {
        y = qn_biquad_step(&bp, 1.0);
    }
    for (int i = 0; i < 4000; i++) {
        y = qn_biquad_step(&bp, 1.0);
    }
    check_close(y, 0.0, 1e-6, "band-pass steady state of a 1 g step is 0");
    /* amplitude of a 3 Hz sine (inside the band) after settling is ~1 */
    qn_biquad_init_bandpass(&bp, 1.0, 10.0, 100.0);
    double peak = 0.0;

    for (int i = 0; i < 4000; i++) {
        y = qn_biquad_step(&bp, sin(2.0 * 3.14159265358979323846 * 3.0 * i / 100.0));
        if (i > 3000 && fabs(y) > peak) {
            peak = fabs(y);
        }
    }
    check(peak > 0.6 && peak < 1.4, "band-pass passes a 3 Hz sine near unit gain");
    /* 15 Hz (outside the 1-10 band) is attenuated */
    qn_biquad_init_bandpass(&bp, 1.0, 10.0, 100.0);
    peak = 0.0;
    for (int i = 0; i < 4000; i++) {
        y = qn_biquad_step(&bp, sin(2.0 * 3.14159265358979323846 * 15.0 * i / 100.0));
        if (i > 3000 && fabs(y) > peak) {
            peak = fabs(y);
        }
    }
    check(peak < 0.5, "band-pass attenuates a 15 Hz sine");
}

static void test_sta_lta_on_synthetic_step(void)
{
    struct qn_detector d;
    double phase = 0.0;
    int pick = -1;
    int picks = 0;
    const int n_quiet = 1500;
    const int onset = 2000; /* sample index where the 2 Hz burst starts */

    qn_detector_init(&d);
    for (int n = 0; n < 3500; n++) {
        double x = 0.05 * sin(2.0 * 3.14159265358979323846 * 1.7 * n / 100.0); /* 0.05 mg noise */

        if (n >= onset) {
            x += 1.0 * sin(2.0 * 3.14159265358979323846 * 2.0 * n / 100.0);
        }
        phase += x;
        if (qn_detector_step(&d, x)) {
            picks++;
            if (pick < 0) {
                pick = (int)d.pick_n;
            }
        }
        (void)phase;
    }
    check(picks == 1, "one trigger on a synthetic step");
    /* the pick is the trigger minus the STA group delay (25 samples): before the onset by
     * at most the STA window, after the onset the trigger needs STA to fill */
    check(pick >= onset - 30 && pick <= onset + 10, "pick is near the onset minus the group delay");
    check(d.trigger_n >= onset && d.trigger_n <= onset + 60,
          "the trigger fires as the STA fills after the onset");
    (void)n_quiet;
}

/* The rule of the statement on ratios around its limits: bursts of growing length, each
 * compared with the count of consecutive ratios at or above 4.0 computed here. */
static void test_confirmation_count(void)
{
    static double e[1600];
    int refused_max = 0, confirmed_min = 0;

    for (int len = 1; len <= 80; len++) {
        struct qn_detector d;
        int run = 0, longest = 0, first = -1, want = -1, got = -1;
        double sta = 0.0, lta = 0.0;

        qn_detector_init(&d);
        for (int i = 0; i < 1600; i++) {
            double x = (i >= 1200 && i < 1200 + len) ? 3.0 : 1.0;

            e[i] = x * x;
            sta += e[i] - (i >= 50 ? e[i - 50] : 0.0);
            lta += e[i] - (i >= 1000 ? e[i - 1000] : 0.0);
            if (i >= 999 && (sta / 50.0) / (lta / 1000.0) >= QN_TRIGGER_RATIO) {
                first = run == 0 ? i : first;
                run++;
                longest = run > longest ? run : longest;
                if (run == 51 && want < 0) {
                    want = first - 25;
                }
            } else {
                run = 0;
            }
            if (qn_detector_step(&d, x) && got < 0) {
                got = (int)d.pick_n;
            }
        }
        if (want < 0) {
            refused_max = longest;
        } else if (confirmed_min == 0) {
            confirmed_min = longest;
        }
        if (got != want) {
            printf("  %d consecutive ratios >= 4.0: pick_n %d, want %d (-1 = no pick)\n", longest,
                   got, want);
            check(0, "the first crossing plus 50 more samples confirm a pick, fewer do not");
            return;
        }
    }
    check(refused_max == 50 && confirmed_min == 51,
          "the bursts offer 50 (refused) and 51 (confirmed) consecutive samples");
}

/* No comparison before the LTA window is full, and one pick until the ratio has fallen below
 * QN_REARM_RATIO. */
static void test_start_and_rearm(void)
{
    struct qn_detector d;
    int early = 0, held = 0, again = 0;

    qn_detector_init(&d);
    for (int i = 0; i < 990; i++) {
        early += qn_detector_step(&d, i >= 800 ? 5.0 : 0.1);
    }
    check(early == 0, "no pick before 1000 samples, whatever the ratio");
    qn_detector_init(&d);
    for (int i = 0; i < 1500; i++) { /* after the first burst the ratio stays above 2 */
        held += qn_detector_step(&d, i < 1200 ? 1.0 : i < 1280 ? 3.0 : i < 1380 ? 2.0 : 6.0);
    }
    check(held == 1, "no second pick while the ratio has not been below 1.5");
    qn_detector_init(&d);
    for (int i = 0; i < 1700; i++) { /* here it falls to 0.6 between the bursts */
        again += qn_detector_step(&d, i < 1200 ? 1.0 : i < 1280 ? 3.0 : i < 1500 ? 1.0 : 6.0);
    }
    check(again == 2, "re-armed below 1.5: a later burst is a second pick");
}

/* The dead sensor through the same filters as process_sample(): exactly 1 g for 45 s. */
static void test_flat_line_gives_no_pick(void)
{
    struct qn_detector d;
    int picks = 0;

    qn_detector_init(&d);
    for (int i = 0; i < 4500; i++) {
        picks += qn_detector_step(&d, qn_biquad_step(&d.bp2, qn_biquad_step(&d.bp, 1000.0)));
    }
    check(picks == 0, "a sensor stuck at 1 g gives no pick");
}

static void test_sync_and_holdover(void)
{
    struct qn_sync s;

    qn_sync_init(&s);
    /* station clock runs 180 ppm fast: local = net * (1 - 180e-6) */
    for (int k = 0; k < 20; k++) {
        uint32_t net = (uint32_t)k * 200000u;
        uint32_t rx = (uint32_t)(net * (1.0 - 180e-6)); /* the beacon's first byte, local */

        qn_sync_on_beacon(&s, rx, net);
    }
    int64_t got = qn_sync_net_now(&s, (uint32_t)(4000000.0 * (1.0 - 180e-6)));
    check(llabs(got - 4000000) <= 1000, "regressed clock within 1 ms after 20 beacons");
    /* hold over 5 missing beacons (1 s): the station's clock drifts 180 ppm */
    int64_t local = (int64_t)(5000000.0 * (1.0 - 180e-6));

    check(llabs(qn_sync_net_now(&s, (uint32_t)local) - 5000000) <= 500,
          "holdover stays within 0.5 ms over a 1 s beacon gap");
    /* a crystal 400 ppm fast and the 8 s beacon gap of F5: without the drift term the error
     * is 3.2 ms */
    qn_sync_init(&s);
    for (int k = 0; k < 20; k++) {
        uint32_t net = 10000000u + (uint32_t)k * 200000u;

        qn_sync_on_beacon(&s, (uint32_t)(net * (1.0 + 400e-6)), net);
    }
    check(llabs(qn_sync_net_now(&s, (uint32_t)(21800000.0 * (1.0 + 400e-6))) - 21800000) <= 500,
          "holdover stays within 0.5 ms over an 8 s beacon gap at 400 ppm");
}

static void test_health_flat_line(void)
{
    struct qn_health h;

    qn_health_init(&h);
    for (int i = 0; i < 600; i++) {
        qn_health_step(&h, 1000.0); /* 1 g constant */
    }
    check(!h.ok, "flat line (constant 1 g, no noise) is unhealthy after 5 s");
    qn_health_init(&h);
    for (int i = 0; i < 600; i++) {
        qn_health_step(&h, 1000.0 + sqrt(2.0) * sin(i * 0.7)); /* 1 mg rms on 1 g */
    }
    check(h.ok, "a 1 mg noise floor is healthy");
    check_close(h.rms_mg, 1.0, 0.05, "rms_mg is the RMS about the mean, in mg");
    for (int limit = 0; limit < 2; limit++) {
        double rms = limit ? 0.055 : 0.045;

        qn_health_init(&h);
        for (int i = 0; i < 600; i++) {
            qn_health_step(&h, 1000.0 + ((i & 1) ? rms : -rms));
        }
        check(h.ok == (limit == 1), "0.045 mg is unhealthy and 0.055 mg healthy (limit 0.05 mg)");
    }
    qn_health_init(&h);
    for (int i = 0; i < 1000; i++) { /* noise, then flat: the noise leaves a 500-sample window */
        qn_health_step(&h, 1000.0 + (i >= 501 ? 0.0 : (i & 1) ? 3.0 : -3.0));
    }
    check(h.ok, "499 flat samples after noise: still healthy (5 s window)");
    qn_health_step(&h, 1000.0);
    check(!h.ok, "500 flat samples after noise: unhealthy");
}

static void test_retransmit_on_missing_ack(void)
{
    struct qn_retx r;

    qn_retx_init(&r);
    qn_retx_on_sent(&r, 4, 10, false);
    check(r.pending && !r.send_now, "first send is pending, not a retransmission");
    qn_retx_on_ack(&r, (uint8_t)(1u << 4), 4, 11);
    check(!r.pending && !r.send_now, "ACK bit 1 clears the pending frame");
    qn_retx_on_sent(&r, 5, 300, false);
    qn_retx_on_ack(&r, 0, 4, 300);
    check(r.pending && !r.send_now, "a beacon of the frame's own superframe says nothing about it");
    qn_retx_on_ack(&r, (uint8_t)(1u << 4), 4, 301);
    check(!r.pending, "the next beacon acknowledges it, also past superframe 255");
    qn_retx_on_sent(&r, 4, 20, false);
    qn_retx_on_ack(&r, 0, 4, 21);
    check(r.pending && r.send_now && r.retries == 1, "ACK bit 0 schedules one retransmission");
    qn_retx_on_sent(&r, 4, 21, true);
    check(!r.send_now, "the retransmission is sent once in the next slot");
    qn_retx_on_ack(&r, 0, 4, 22);
    check(r.send_now && r.retries == 2, "second missing ACK schedules a second retransmission");
    qn_retx_on_sent(&r, 4, 22, true);
    qn_retx_on_ack(&r, 0, 4, 23);
    qn_retx_on_sent(&r, 4, 23, true);
    qn_retx_on_ack(&r, 0, 4, 24);
    check(!r.pending && !r.send_now && r.retries == 3, "at most 3 retransmissions");
}

int main(void)
{
    test_crc_vectors();
    test_frame_round_trip();
    test_biquad_step_responses();
    test_sta_lta_on_synthetic_step();
    test_confirmation_count();
    test_start_and_rearm();
    test_flat_line_gives_no_pick();
    test_sync_and_holdover();
    test_health_flat_line();
    test_retransmit_on_missing_ack();
    printf("%d checks, %d failed\n", checks, failures);
    if (failures == 0) {
        printf("ALL PASS\n");
        return 0;
    }
    return 1;
}
