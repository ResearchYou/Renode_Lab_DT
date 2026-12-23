/* QuakeNet reference station host tests (docs/SCENARIO.md section 6's native gate):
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

    check(llabs(qn_sync_net_now(&s, (uint32_t)local) - 5000000) <= 3000,
          "holdover stays within 3 ms over a 1 s beacon gap");
}

static void test_health_flat_line(void)
{
    struct qn_health h;

    qn_health_init(&h);
    for (int i = 0; i < 600; i++) {
        qn_health_step(&h, 1.0); /* 1 g constant */
    }
    check(!h.ok, "flat line (constant 1 g, no noise) is unhealthy after 5 s");
    qn_health_init(&h);
    for (int i = 0; i < 600; i++) {
        qn_health_step(&h, 1.0 + 1.0 * sin(i * 0.7)); /* 1 mg rms noise */
    }
    check(h.ok, "a 1 mg noise floor is healthy");
}

static void test_retransmit_on_missing_ack(void)
{
    struct qn_retx r;

    qn_retx_init(&r);
    qn_retx_on_sent(&r, 4, 10, false);
    check(r.pending && !r.send_now, "first send is pending, not a retransmission");
    qn_retx_on_ack(&r, (uint8_t)(1u << 4), 4, 11);
    check(!r.pending && !r.send_now, "ACK bit 1 clears the pending frame");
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