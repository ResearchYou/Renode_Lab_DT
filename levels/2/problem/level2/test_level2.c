/* QuakeNet level 2 host tests. Copy this file and the Makefile next to it to firmware/tests.
 * The cases of level 1 that still hold are taken from test_quakenet.c; its rule of 51 samples does
 * not. The graded suite has more cases of each kind, and its numbers are drawn per run. */
#define main level1_main
#include "test_quakenet.c"
#undef main

#include "quakenet2.h"

#define PI 3.14159265358979323846
#define BEACON_BYTES 14u

/* ---- the beacon parser ---- */

static struct qn_rx rx;
static uint32_t clock_us, heard, first_us;
static struct qn_beacon last;

static void hear(const uint8_t *data, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        clock_us += 7u;
        if (qn_rx_feed(&rx, data[i], clock_us, &last)) {
            heard = heard * 100u + (uint32_t)i + 1u; /* on which byte: 14 is the last one */
        }
    }
}

static void whole_beacon(uint8_t out[QN_MAX_FRAME], uint32_t net_us, uint8_t ack)
{
    uint8_t payload[7];

    qn_put_u32(payload, net_us);
    qn_put_u16(payload + 4, (uint16_t)(net_us / 200000u));
    payload[6] = ack;
    (void)qn_frame_build(out, QN_TYPE_BEACON, 0, 9, payload, sizeof(payload));
}

/* n bytes of something else, then a beacon: it has to be reported on its 14th byte, with the time
 * of its own first byte. */
static void behind(const uint8_t *junk, size_t n, const char *what)
{
    uint8_t b[QN_MAX_FRAME];

    whole_beacon(b, 0x017E0A7Eu, 0x5A);
    qn_rx_init(&rx);
    memset(&last, 0, sizeof(last));
    heard = 0;
    hear(junk, n);
    first_us = clock_us + 7u;
    hear(b, BEACON_BYTES);
    if (heard != BEACON_BYTES) {
        printf("  behind %s, %zu byte(s): reported on byte(s) %u, want 14\n", what, n, heard);
    }
    check(heard == BEACON_BYTES, "the beacon is reported once, on its last byte");
    check(last.t_first_us == first_us && last.net_us == 0x017E0A7Eu && last.ack == 0x5A &&
              last.sf == 0x017E0A7Eu / 200000u,
          "with the time of its own first byte and its fields");
}

static void test_parser(void)
{
    static const uint8_t claims[] = {0x7E, 0x14, 0x3B, 0xC4, 0x91};
    static const uint8_t start[] = {0x7E, 0x7E, 0x7E};
    static const uint8_t payload[7] = {1, 2, 3, 4, 5, 6, 7};
    uint8_t b[QN_MAX_FRAME];

    behind(claims, 0, "nothing");
    whole_beacon(b, 5000000u, 1);
    for (size_t n = 1; n < BEACON_BYTES; n++) {
        behind(b, n, "a cut beacon");
    }
    behind(claims, 1, "a start byte");
    behind(claims, sizeof(claims), "a start byte with a length of 20");
    behind(start, sizeof(start), "three start bytes");
    b[7] ^= 0x10;
    behind(b, BEACON_BYTES, "a beacon with a wrong bit");
    (void)qn_frame_build(b, QN_TYPE_BEACON, 3, 9, payload, sizeof(payload));
    behind(b, BEACON_BYTES, "a beacon frame of station 3");
}

/* ---- detector, peak, displacement ---- */

static double noise(void) /* near enough to a normal distribution of 1 */
{
    static uint32_t x = 2463534242u;
    double sum = 0.0;

    for (int i = 0; i < 12; i++) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        sum += x / 4294967296.0;
    }
    return sum - 6.0;
}

static double smooth(double u)
{
    u = u < 0.0 ? 0.0 : u > 1.0 ? 1.0 : u;
    return u * u * (3.0 - 2.0 * u);
}

/* Displacement in um, u seconds after the onset: hz, growing to um in 0.3 s, five times as large
 * from `late` seconds on. */
static double moved(double u, double hz, double um, double late)
{
    return um * smooth(u / 0.3) * (1.0 + 4.0 * smooth((u - late) / 0.25)) * sin(2.0 * PI * hz * u);
}

static double z_mg(int i, int onset, double hz, double um, double late, double noise_mg)
{
    double u = (i - onset) / 100.0;
    double acc = (moved(u + 0.01, hz, um, late) - 2.0 * moved(u, hz, um, late) +
                  moved(u - 0.01, hz, um, late)) * 1e4; /* um/s2 */

    return 1000.0 + noise_mg * noise() + (u > -0.02 ? acc / 9806.65 : 0.0);
}

static bool detect(struct qn_detector *d, double z)
{
    return qn_detector_step(d, qn_biquad_step(&d->bp2, qn_biquad_step(&d->bp, z)));
}

static void test_bursts(void)
{
    for (int k = 0; k < 40; k++) {
        struct qn_detector d;
        double seconds = 0.1 * (1 + k % 5), hz = 2.0 + 0.75 * (k % 9), mg = 6.0 + k;
        int picks = 0;

        qn_detector_init(&d);
        for (int i = 0; i < 1700; i++) {
            double u = i / 100.0 - 12.0;
            double z = 1000.0 + noise();

            if (u > 0.0 && u < seconds) {
                z += mg * smooth(fmin(u, seconds - u) / 0.05) * sin(2.0 * PI * hz * u + k);
            }
            picks += detect(&d, z);
        }
        if (picks != 0) {
            printf("  %.1f s of %.2f Hz, %.0f mg over 1 mg of noise: a pick\n", seconds, hz, mg);
        }
        check(picks == 0, "no pick from a burst of up to 0.5 s");
    }
}

static void test_arrivals(void)
{
    for (int k = 0; k < 4; k++) {
        struct qn_detector d;
        double hz = 2.0 + 0.3 * k;
        int onset = 1500 + 90 * k, picks = 0;

        qn_detector_init(&d);
        for (int i = 0; i < onset + 400; i++) {
            picks += detect(&d, z_mg(i, onset, hz, 1000.0 / (hz * hz), 1.0, 1.0));
        }
        check(picks == 1, "one pick from an arrival");
        check_close(d.pick_n, onset, 10.0, "the pick is within 10 samples of the arrival");
    }
}

/* The statement promises 1.86 s and no more: 14 against 1 for 172 samples keeps the ratio at or above
 * 4.0 for exactly that. */
static void test_long_hold(void)
{
    struct qn_detector d;
    int picks = 0;

    qn_detector_init(&d);
    for (int i = 0; i < 1600; i++) {
        picks += qn_detector_step(&d, i >= 1200 && i < 1372 ? 14.0 : 1.0);
    }
    check(picks == 1, "every P wave holds the ratio at or above 4.0 for at least 1.86 s, some no longer: "
                      "one pick from such a wave");
}

static void test_peak(void)
{
    static const struct {
        int at;
        double want; /* 0.1 mg */
    } spikes[] = {{-1, 50.0}, {0, 420.0}, {99, 420.0}, {100, 50.0}};

    for (int k = 0; k < 4; k++) {
        struct qn_detector d;

        qn_detector_init(&d);
        for (int i = 0; i < 1260; i++) {
            double x = i >= 1100 && i < 1200 ? 5.0 : 1.0;

            (void)qn_detector_step(&d, i == 1100 + spikes[k].at ? -42.0 : x);
        }
        check_close(qn_pick_peak(&d, 1100u), spikes[k].want, 5.0,
                    "peak: the largest |z| of 100 samples from the pick on");
    }
}

static void test_displacement(void)
{
    static const struct {
        double hz, um, late, noise_mg, want;
        const char *what;
    } c[] = {
        {2.0, 150.0, 9.0, 0.0, 150.0, "150 um of 2 Hz, no noise"},
        {1.5, 300.0, 9.0, 1.0, 300.0, "300 um of 1.5 Hz over 1 mg of noise"},
        {2.5, 200.0, 9.0, 1.2, 200.0, "200 um of 2.5 Hz over 1.2 mg of noise"},
        {2.0, 100.0, 2.3, 0.6, 500.0, "2 Hz, 100 um, and 500 um in the last 0.7 s"},
        {2.0, 100.0, 3.1, 0.6, 100.0, "2 Hz, 100 um, and 500 um after the 3 s"},
    };

    for (size_t k = 0; k < sizeof(c) / sizeof(c[0]); k++) {
        static struct qn_pd p;
        double got;

        qn_pd_init(&p);
        for (int i = 0; i < 2360; i++) {
            qn_pd_step(&p, z_mg(i, 2000, c[k].hz, c[k].um, c[k].late, c[k].noise_mg));
        }
        got = qn_pd_um(&p, 2000u);
        if (!(got > c[k].want / 1.5 && got < c[k].want * 1.5)) {
            printf("  %s: Pd %.0f um\n", c[k].what, got);
        }
        check(got > c[k].want / 1.5 && got < c[k].want * 1.5, "Pd within a factor of 1.5");
    }
}

int main(void)
{
    test_crc_vectors();
    test_frame_round_trip();
    test_biquad_step_responses();
    test_sta_lta_on_synthetic_step();
    test_flat_line_gives_no_pick();
    test_sync_and_holdover();
    test_health_flat_line();
    test_retransmit_on_missing_ack();
    test_parser();
    test_bursts();
    test_arrivals();
    test_long_hold();
    test_peak();
    test_displacement();
    printf("%d checks, %d failed\n", checks, failures);
    if (failures == 0) {
        printf("ALL PASS\n");
    }
    return failures != 0;
}
