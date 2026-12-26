/* The station's detector on the eight bench traces, as the station's main.c drives it:
 * QnAccel Skip = accel_skip(boot_ms), one fresh boot per trace, beacons seen before the
 * detector acts, qn_sync_net_now no earlier than a beacon. Used by run_sim.audit_check() to
 * predict station-audit on the host. Reads the bench_traces blob and skips, prints picks. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "quakenet.h"
#if __has_include("quakenet2.h")
#include "quakenet2.h"
#define AUDIT_HAS_L2 1
#endif

#define BENCH_MAGIC 0x514E4243u
#define MAX_PICKS 16u

static uint32_t rd_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static int16_t rd_i16(const uint8_t *p)
{
    return (int16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static int32_t step_ug(int16_t step)
{
    int64_t num = (int64_t)step * 1000000;
    int64_t sign = num < 0 ? -1 : 1;
    uint64_t a = (uint64_t)(num < 0 ? -num : num);
    uint64_t q = a / 4096u, r = a % 4096u;

    if (r > 2048u || (r == 2048u && (q & 1u) != 0u)) {
        q++;
    }
    return (int32_t)(sign * (int64_t)q);
}

int main(int argc, char **argv)
{
    FILE *f;
    uint8_t hdr[12];
    uint32_t ntrace;

    if (argc < 3) {
        fprintf(stderr, "usage: %s TRACES.bin SKIP...\n", argv[0]);
        return 2;
    }
    f = fopen(argv[1], "rb");
    if (f == NULL || fread(hdr, 1, 12, f) != 12 || rd_u32(hdr) != BENCH_MAGIC) {
        fprintf(stderr, "bad traces file\n");
        return 2;
    }
    ntrace = rd_u32(hdr + 4);
    if ((uint32_t)argc != ntrace + 2u) {
        fprintf(stderr, "need %u skips\n", (unsigned)ntrace);
        return 2;
    }
    for (uint32_t t = 0; t < ntrace; t++) {
        uint8_t lb[4];
        uint32_t n, skip, npick = 0, picks[MAX_PICKS];
        int16_t *steps;
        struct qn_detector det;
        struct qn_sync sync;
        struct qn_health health;
        struct qn_retx retx;
        struct qn_biquad hp_health;
#if AUDIT_HAS_L2
        struct qn_pd pd;
        struct qn_rx rx;
#endif

        if (fread(lb, 1, 4, f) != 4) {
            return 2;
        }
        n = rd_u32(lb);
        steps = malloc((n + 1u) * sizeof(*steps));
        if (steps == NULL) {
            return 2;
        }
        for (uint32_t k = 0; k < n; k++) {
            uint8_t b[2];
            if (fread(b, 1, 2, f) != 2) {
                return 2;
            }
            steps[k] = rd_i16(b);
        }
        if ((2u * n) % 4u != 0u) {
            (void)fgetc(f);
            (void)fgetc(f);
        }
        skip = (uint32_t)strtoul(argv[t + 2], NULL, 10);
        qn_detector_init(&det);
        qn_sync_init(&sync);
        qn_health_init(&health);
        qn_retx_init(&retx);
        qn_biquad_init_highpass(&hp_health, 0.075, QN_RATE_HZ);
#if AUDIT_HAS_L2
        qn_rx_init(&rx);
        qn_pd_init(&pd);
#endif
        /* A beacon arrives before the detector can act (the station is synced well before the
         * LTA fills at 10 s). */
        qn_sync_on_beacon(&sync, 0, 0);
        for (uint32_t k = skip; k < n; k++) {
            double z_mg = (double)step_ug(steps[k]) / (double)QN_ONE_G;
            double z_bp = qn_biquad_step(&det.bp2, qn_biquad_step(&det.bp, z_mg));
            bool trig;

            qn_health_step(&health, z_mg);
#if AUDIT_HAS_L2
            qn_pd_step(&pd, z_mg);
#endif
            (void)qn_sync_net_now(&sync, (uint32_t)((k - skip + 1u) * 10000u));
            trig = qn_detector_step(&det, z_bp);
            if (trig && npick < MAX_PICKS) {
                picks[npick++] = skip + det.pick_n;
            }
        }
        free(steps);
        printf("AUDIT trace=%u picks=", (unsigned)t);
        if (npick == 0u) {
            printf("none");
        } else {
            for (uint32_t i = 0; i < npick; i++) {
                printf("%s%u", i == 0u ? "" : ",", (unsigned)picks[i]);
            }
        }
        printf("\n");
    }
    fclose(f);
    return 0;
}