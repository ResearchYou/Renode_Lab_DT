/*
 * QuakeNet detector bench: the participant's code (src/quakenet.c, linked with the
 * participant's headers exactly as the station firmware links it) driven as the station's
 * main.c drives it, on the run's bench traces.
 *
 * The traces are generated from the run's seed after the build and loaded by the Renode script
 * at BENCH_DATA_ADDR (trusted/gen/bench_traces.py):
 *   u32 magic 0x514E4243, u32 ntrace, u32 seed; per trace u32 n, i16 steps[n], padded to 4 bytes.
 * Each trace is one fresh station boot: the band-pass sections, health, detector and (level 2)
 * Pd get every sample, and the participant's clock sync and retransmission functions get
 * beacons drawn from the seed at the network's 200 ms beacon period and the 100 Hz sample clock
 * (trusted/bench/bench_loop.h). Every pick the detector returns is printed on the trace's line:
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
#include "bench_loop.h"

#define BENCH_DATA_ADDR 0x080E0000u
#define BENCH_MAGIC 0x514E4243u
#define MAX_PICKS 16u

static struct qn_bench_state state;

static uint32_t rd_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static int16_t rd_i16(const uint8_t *p)
{
    return (int16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

int main(void)
{
    const uint8_t *base = BENCH_BASE;
    uint32_t ntrace;
    uint32_t seed;
    const uint8_t *p;
    const uint8_t *end;

    if (rd_u32(base) != BENCH_MAGIC) {
        printk("BENCH ERR magic\n");
        for (;;) {
            k_sleep(K_FOREVER);
        }
    }
    ntrace = rd_u32(base + 4);
    seed = rd_u32(base + 8);
    p = base + 12;
    end = base + 0x1C000u;
    for (uint32_t t = 0; t < ntrace; t++) {
        uint32_t n = rd_u32(p);
        uint32_t picks[MAX_PICKS];
        uint32_t npick;

        p += 4;
        if ((uintptr_t)p + 2u * n > end) {
            printk("BENCH ERR length %u\n", (unsigned)n);
            break;
        }
        npick = qn_bench_run_trace(&state, (const int16_t *)p, n, seed, t, picks,
                                   MAX_PICKS);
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