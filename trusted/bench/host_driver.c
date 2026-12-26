/* The bench's detector loop on the host, for fly.py and the equality test: reads a traces file
 * (trusted/gen/bench_traces.py format) and prints the same lines as trusted/bench/src/main.c. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "quakenet.h"
#if __has_include("quakenet2.h")
#include "quakenet2.h"
#define QN_BENCH_HAS_L2 1
#else
#define QN_BENCH_HAS_L2 0
#endif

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

int main(int argc, char **argv)
{
    FILE *f;
    uint8_t hdr[8];
    uint32_t ntrace;

    if (argc != 2) {
        fprintf(stderr, "usage: %s TRACES.bin\n", argv[0]);
        return 2;
    }
    f = fopen(argv[1], "rb");
    if (f == NULL || fread(hdr, 1, 8, f) != 8 || rd_u32(hdr) != BENCH_MAGIC) {
        fprintf(stderr, "bad traces file\n");
        return 2;
    }
    ntrace = rd_u32(hdr + 4);
    for (uint32_t t = 0; t < ntrace; t++) {
        uint8_t lb[4];
        uint32_t n, picks[MAX_PICKS], npick = 0;
        int16_t *steps;

        if (fread(lb, 1, 4, f) != 4) {
            return 2;
        }
        n = rd_u32(lb);
        steps = malloc(n * sizeof(*steps));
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
        qn_detector_init(&detector);
        qn_health_init(&health);
#if QN_BENCH_HAS_L2
        qn_pd_init(&pd);
#endif
        for (uint32_t k = 0; k < n; k++) {
            int32_t ug = ug_of_steps(steps[k]);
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
        free(steps);
        printf("BENCH trace=%u picks=", (unsigned)t);
        if (npick == 0u) {
            printf("none");
        } else {
            for (uint32_t i = 0; i < npick; i++) {
                printf("%s%u", i == 0u ? "" : ",", (unsigned)picks[i]);
            }
        }
        printf("\n");
    }
    printf("BENCH done traces=%u\n", (unsigned)ntrace);
    fclose(f);
    return 0;
}
