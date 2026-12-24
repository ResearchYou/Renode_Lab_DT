/* Native replay of a station's detector on one RESD stream (tests/margins/sweep.py).
 *
 *     pick_sim < samples        # one Z sample in micro-g per line
 *
 * Links the given quakenet.c, feeds it what accel_isr and process_sample() feed it and prints
 * one line per confirmed trigger: "<pick_n> <n at confirmation>". */
#include <stdio.h>

#include "quakenet.h"

static struct qn_detector det;

int main(void)
{
    long z;

    qn_detector_init(&det);
    while (scanf("%ld", &z) == 1) {
        double mg = (double)z / (double)QN_ONE_G;
        double bp = qn_biquad_step(&det.bp2, qn_biquad_step(&det.bp, mg));

        if (qn_detector_step(&det, bp)) {
            printf("%u %u\n", (unsigned)det.pick_n, (unsigned)det.n);
        }
    }
    return 0;
}
