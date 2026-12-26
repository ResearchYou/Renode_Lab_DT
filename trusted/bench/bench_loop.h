/* The bench's drive of the participant's detector, shared by the target bench firmware
 * (trusted/bench/src/main.c) and the host model (trusted/bench/host_driver.c) so both call the
 * same participant functions with the same values.
 *
 * A station's main.c calls, around each sample and each beacon of its one 45 s run:
 *   once: qn_detector_init, qn_sync_init, qn_health_init, qn_retx_init,
 *         qn_biquad_init_highpass(&hp_health, 0.075, QN_RATE_HZ); level 2 also qn_rx_init,
 *         qn_pd_init;
 *   every 200 ms beacon: qn_rx_feed (level 2) then qn_sync_on_beacon and qn_retx_on_ack, and
 *         qn_retx_on_sent when an ACK is missing and the slot resends;
 *   every sample: qn_biquad_step twice, qn_health_step, qn_pd_step (level 2),
 *         qn_detector_step, and qn_sync_net_now at the sample's local time;
 *   on a pick: qn_sync_net_now at pick_local, qn_pick_peak (level 2), qn_retx_on_sent;
 *         around 3 s after the pick: qn_pd_um (level 2).
 *
 * Beacon times are drawn from the run's seed at the network's beacon period: a local clock
 * offset and drift (within the station draw's +-400 ppm) and a station id 1..6; the ACK bitmap
 * of each beacon is drawn too. Each trace is one fresh station boot, so all state is reset per
 * trace. The sample's local time is the 100 Hz sample clock of virtual time (k * 10 ms). */
#ifndef QN_BENCH_LOOP_H
#define QN_BENCH_LOOP_H

#include <stdbool.h>
#include <stdint.h>

#include "quakenet.h"

#ifndef QN_BENCH_HAS_L2
#define QN_BENCH_HAS_L2 0
#endif

struct qn_bench_state {
    struct qn_detector detector;
    struct qn_sync netclock;
    struct qn_health health;
    struct qn_retx retx;
    struct qn_biquad hp_health;
#if QN_BENCH_HAS_L2
    struct qn_pd pd;
    struct qn_rx rx;
#endif
};

static inline uint32_t qn_bench_next(uint32_t *s)
{
    *s = *s * 1664525u + 1013904223u;
    return *s;
}

static inline uint32_t qn_bench_local(uint32_t net_us, uint32_t offset_us, int32_t drift_x1000)
{
    int64_t d = ((int64_t)drift_x1000 * (int64_t)net_us) / 1000000000;

    return (uint32_t)((int64_t)net_us + (int64_t)offset_us + d);
}

/* Runs one trace of n samples; returns the number of picks (their indices in picks). */
static inline uint32_t qn_bench_run_trace(struct qn_bench_state *st, const int16_t *steps,
                                          uint32_t n, uint32_t seed, uint32_t trace,
                                          uint32_t *picks, uint32_t max_picks)
{
    uint32_t rng = seed ^ (0x9E3779B9u * (trace + 1u));
    uint32_t ack_rng;
    uint32_t station_id;
    uint32_t offset_us;
    int32_t drift_x1000;
    uint32_t npick = 0;
    bool event_picked = false;
    bool amp_measured = false;
    uint32_t pick_sample = 0;
    uint32_t next_sf = 0;
    const uint32_t sample_us = 1000000u / QN_RATE_HZ;
    const uint32_t beacon_bytes = QN_BEACON_LEN + 7u; /* 14: len..payload + CRC, as qn_frame_build */

    (void)qn_bench_next(&rng);
    station_id = 1u + qn_bench_next(&rng) % QN_STATION_COUNT;
    offset_us = qn_bench_next(&rng) % 40000u; /* boot offset 0..40 ms */
    drift_x1000 = (int32_t)(qn_bench_next(&rng) % 800001u) - 400000; /* +-400 ppm in 1e9 us/us */
    ack_rng = rng ^ 0x5BD1E995u;

    qn_detector_init(&st->detector);
    qn_sync_init(&st->netclock);
    qn_health_init(&st->health);
    qn_retx_init(&st->retx);
    qn_biquad_init_highpass(&st->hp_health, 0.075, QN_RATE_HZ);
#if QN_BENCH_HAS_L2
    qn_rx_init(&st->rx);
    qn_pd_init(&st->pd);
#endif

    for (uint32_t k = 0; k < n; k++) {
        uint32_t local_us = k * sample_us;

        /* Beacons of the network at net 0, 200 ms, 400 ms, ... whose last byte has arrived. */
        for (;;) {
            uint32_t net_us = next_sf * QN_SUPERFRAME_US;
            uint32_t first = qn_bench_local(net_us, offset_us, drift_x1000);
            uint32_t last = first + (beacon_bytes - 1u) * QN_AIR_US_PER_BYTE;
            uint8_t ack;
            uint8_t frame[QN_BEACON_LEN + 7u];

            if (net_us >= n * sample_us || last > local_us) {
                break;
            }
            ack = (uint8_t)(qn_bench_next(&ack_rng) & 0x7Eu);
            uint8_t payload[7];
            qn_put_u32(payload, net_us);
            qn_put_u16(payload + 4, (uint16_t)(next_sf & 0xFFFFu));
            payload[6] = ack;
            (void)qn_frame_build(frame, QN_TYPE_BEACON, 0u, (uint8_t)(next_sf & 0xFFu), payload, 7u);
#if QN_BENCH_HAS_L2
            {
                struct qn_beacon b;
                for (uint32_t i = 0; i < beacon_bytes; i++) {
                    if (qn_rx_feed(&st->rx, frame[i],
                                   first + i * QN_AIR_US_PER_BYTE, &b)) {
                        qn_sync_on_beacon(&st->netclock, b.t_first_us, b.net_us);
                        qn_retx_on_ack(&st->retx, b.ack, (uint8_t)station_id,
                                       b.net_us / QN_SUPERFRAME_US);
                        if (st->retx.send_now) {
                            qn_retx_on_sent(&st->retx, st->retx.seq,
                                            b.net_us / QN_SUPERFRAME_US, true);
                        }
                    }
                }
            }
#else
            qn_sync_on_beacon(&st->netclock, first, net_us);
            qn_retx_on_ack(&st->retx, ack, (uint8_t)station_id, net_us / QN_SUPERFRAME_US);
            if (st->retx.send_now) {
                qn_retx_on_sent(&st->retx, st->retx.seq, net_us / QN_SUPERFRAME_US, true);
            }
#endif
            next_sf++;
        }

        {
            int32_t ug;
            int64_t num;
            int64_t sign;
            uint64_t a, q, r;
            uint32_t n_before = st->detector.n;
            double z_mg, z_bp;
            bool trig_now;

            /* quake_gen.quantise_ug(): steps * 1e6 / 4096, rounded half to even. */
            num = (int64_t)steps[k] * 1000000;
            sign = num < 0 ? -1 : 1;
            a = (uint64_t)(num < 0 ? -num : num);
            q = a / 4096u;
            r = a % 4096u;
            if (r > 2048u || (r == 2048u && (q & 1u) != 0u)) {
                q++;
            }
            ug = (int32_t)(sign * (int64_t)q);
            z_mg = (double)ug / (double)QN_ONE_G;
            z_bp = qn_biquad_step(&st->detector.bp2,
                                  qn_biquad_step(&st->detector.bp, z_mg));
            qn_health_step(&st->health, z_mg);
#if QN_BENCH_HAS_L2
            qn_pd_step(&st->pd, z_mg);
#endif
            (void)qn_sync_net_now(&st->netclock, local_us);
            trig_now = qn_detector_step(&st->detector, z_bp);
            if (trig_now) {
                if (npick < max_picks) {
                    picks[npick++] = st->detector.pick_n;
                }
                if (!event_picked) {
                    int64_t pick_local =
                        (int64_t)local_us -
                        (int64_t)(n_before - st->detector.pick_n) * sample_us;
                    uint32_t pick_net =
                        (uint32_t)qn_sync_net_now(&st->netclock, (uint32_t)pick_local);

                    event_picked = true;
                    pick_sample = st->detector.pick_n;
#if QN_BENCH_HAS_L2
                    (void)qn_pick_peak(&st->detector, pick_sample);
#endif
                    qn_retx_on_sent(&st->retx, (uint8_t)station_id,
                                    pick_net / QN_SUPERFRAME_US, false);
                }
            }
#if QN_BENCH_HAS_L2
            if (event_picked && !amp_measured && k + 1u >= pick_sample + QN_PD_SAMPLES) {
                amp_measured = true;
                (void)qn_pd_um(&st->pd, pick_sample);
            }
#endif
        }
    }
    return npick;
}

#endif