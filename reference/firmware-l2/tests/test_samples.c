/* A few samples of what the grader's host tests ask; it has more, with other numbers. Add your own. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fir_state.h"
#include "gain_state.h"
#include "notch_state.h"

static int failed;

static void expect(const char *what, int got, int want, int within)
{
	if (abs(got - want) > within) {
		printf("FAIL %s: got %d, want %d\n", what, got, want);
		failed++;
	} else {
		printf("ok   %s\n", what);
	}
}

int main(void)
{
	static struct fir filter;
	static struct notch notch;
	static int16_t in[2 * GARA_BLOCK];
	static int32_t out[2 * GARA_BLOCK];

	expect("q15_sat(1000)", q15_sat(1000), 1000, 0);
	expect("q15_sat(40000)", q15_sat(40000), 32767, 0);

	/* A constant input: after 62 samples the output is the constant, because the coefficients add up to 1. */
	for (int i = 0; i < 2 * GARA_BLOCK; i++) {
		in[i] = 1000;
	}
	memset(&filter, 0x5A, sizeof(filter));
	fir_reset(&filter);
	fir_block(&filter, &in[0], &out[0]);
	fir_block(&filter, &in[GARA_BLOCK], &out[GARA_BLOCK]);
	expect("constant input, out[100] of block 1", out[100], 1000, 1);
	expect("constant input, out[0] of block 2", out[GARA_BLOCK], 1000, 1);
	expect("constant input, out[30] of block 2", out[GARA_BLOCK + 30], 1000, 1);

	/* The notch: a constant passes, tones of 50, 150 and 250 Hz die away. */
	memset(&notch, 0x5A, sizeof(notch));
	notch_reset(&notch);
	for (int n = 0; n < 60; n++) {
		for (int i = 0; i < GARA_BLOCK; i++) {
			double w = 2 * 3.14159265358979 * (n * GARA_BLOCK + i) / 16000;

			out[i] = (int32_t)lround(1000 + 5000 * sin(50 * w) + 5000 * sin(150 * w) + 5000 * sin(250 * w));
		}
		notch_block(&notch, out);
	}
	expect("constant and hum, out[0] of block 60", out[0], 1000, 6);
	expect("constant and hum, out[64] of block 60", out[64], 1000, 6);

	/* The gain: a straight line from 1.0 to 2.0, then 2.0. */
	static struct gain gain;
	static int16_t loud[GARA_BLOCK];

	for (int i = 0; i < GARA_BLOCK; i++) {
		out[i] = 12800;
	}
	gain_reset(&gain);
	gain_block(&gain, out, loud, 8192);
	expect("gain 1.0 to 2.0, out[63] is half way", loud[63], 19200, 101);
	expect("gain 1.0 to 2.0, out[127]", loud[127], 25600, 101);
	gain_block(&gain, out, loud, 8192);
	expect("gain 2.0, out[0]", loud[0], 25600, 101);

	printf(failed ? "%d failed\n" : "all samples pass\n", failed);
	return failed != 0;
}
