/*
 * QuakeNet detector bench: the participant's detector (src/quakenet.c, linked with the
 * participant's headers exactly as the station firmware links it) fed the run's bench traces.
 *
 * No sensor, no radio. The traces are generated from the run's seed after the build and loaded
 * by the Renode script at BENCH_DATA_ADDR (trusted/gen/bench_traces.py):
 *   u32 magic 0x514E4243, u32 ntrace; per trace u32 n, i16 steps[n], padded to 4 bytes.
 * Each sample is decoded to the generator's micro-g exactly (round half to even), given to the
 * detector through the station's two band-pass sections, and every pick the detector returns is
 * printed on the trace's one line:
 *   BENCH trace=<i> picks=<sample index,...|none>
 * A line "BENCH done traces=<n>" follows the last trace.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "quakenet.h"

#ifdef QN_BENCH_HOST_TEST
extern const uint8_t *qn_bench_host_data;
#define BENCH_BASE qn_bench_host_data
#else
#define BENCH_BASE ((const uint8_t *)(uintptr_t)BENCH_DATA_ADDR)
#endif
#if __has_include("quakenet2.h")
#include "quakenet2.h"
#define QN_BENCH_HAS_L2 1
#else
#define QN_BENCH_HAS_L2 0
#endif

#define BENCH_DATA_ADDR 0x080E0000u
#define BENCH_MAGIC 0x514E4243u
#define MAX_PICKS 16u

static struct qn_detector detector;
static struct qn_health health;
#if QN_BENCH_HAS_L2
static struct qn_pd pd;
#endif

static uint32_t rd_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static int16_t rd_i16(const uint8_t *p)
{
    return (int16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

/* quake_gen.quantise_ug(): steps * 1e6 / 4096, rounded half to even, as Python's round(). */
static int32_t ug_of_steps(int16_t steps)
{
    int64_t num = (int64_t)steps * 1000000;
    int64_t sign = num < 0 ? -1 : 1;
    uint64_t a = (uint64_t)(num < 0 ? -num : num);
    uint64_t q = a / 4096u;
    uint64_t r = a % 4096u;

    if (r > 2048u || (r == 2048u && (q & 1u) != 0u)) {
        q++;
    }
    return (int32_t)(sign * (int64_t)q);
}

int main(void)
{
    const uint8_t *base = BENCH_BASE;
    uint32_t ntrace;
    const uint8_t *p;
    const uint8_t *end;

    if (rd_u32(base) != BENCH_MAGIC) {
        printk("BENCH ERR magic\n");
        for (;;) {
            k_sleep(K_FOREVER);
        }
    }
    ntrace = rd_u32(base + 4);
    p = base + 8;
    end = base + 0x1C000u;
    for (uint32_t t = 0; t < ntrace; t++) {
        uint32_t n = rd_u32(p);
        uint32_t picks[MAX_PICKS];
        uint32_t npick = 0;

        p += 4;
        if ((uintptr_t)p + 2u * n > end) {
            printk("BENCH ERR length %u\n", (unsigned)n);
            break;
        }
        qn_detector_init(&detector);
        qn_health_init(&health);
#if QN_BENCH_HAS_L2
        qn_pd_init(&pd);
#endif
        for (uint32_t k = 0; k < n; k++) {
            int32_t ug = ug_of_steps(rd_i16(p + 2u * k));
            double z_mg = (double)ug / (double)QN_ONE_G;
            double z_bp = qn_biquad_step(&detector.bp2, qn_biquad_step(&detector.bp, z_mg));

            qn_health_step(&health, z_mg);
#if QN_BENCH_HAS_L2
            qn_pd_step(&pd, z_mg);
#endif
            if (qn_detector_step(&detector, z_bp)) {
                if (npick < MAX_PICKS) {
                    picks[npick++] = detector.pick_n;
                }
            }
        }
        printk("BENCH trace=%u picks=", (unsigned)t);
        if (npick == 0u) {
            printk("none");
        } else {
            for (uint32_t i = 0; i < npick; i++) {
                printk("%s%u", i == 0u ? "" : ",", (unsigned)picks[i]);
            }
        }
        printk("\n");
        p += 2u * n;
        if (((2u * n) % 4u) != 0u) {
            p += 4u - ((2u * n) % 4u);
        }
    }
    printk("BENCH done traces=%u\n", (unsigned)ntrace);
    for (;;) {
        k_sleep(K_FOREVER);
    }
    return 0;
}
