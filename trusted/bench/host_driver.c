/* The bench's drive of the participant's code on the host, for fly.py and the equality test:
 * reads a traces file (trusted/gen/bench_traces.py format) and prints the same lines as
 * trusted/bench/src/main.c. */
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
#include "bench_loop.h"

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

int main(int argc, char **argv)
{
    FILE *f;
    uint8_t hdr[12];
    uint32_t ntrace;
    uint32_t seed;

    if (argc != 2) {
        fprintf(stderr, "usage: %s TRACES.bin\n", argv[0]);
        return 2;
    }
    f = fopen(argv[1], "rb");
    if (f == NULL || fread(hdr, 1, 12, f) != 12 || rd_u32(hdr) != BENCH_MAGIC) {
        fprintf(stderr, "bad traces file\n");
        return 2;
    }
    ntrace = rd_u32(hdr + 4);
    seed = rd_u32(hdr + 8);
    for (uint32_t t = 0; t < ntrace; t++) {
        uint8_t lb[4];
        uint32_t n, picks[MAX_PICKS], npick;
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
        npick = qn_bench_run_trace(&state, steps, n, seed, t, picks, MAX_PICKS);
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