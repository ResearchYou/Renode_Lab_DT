/* A few samples of what the grader's host tests ask; it has more, with other numbers. Add your own. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fir_state.h"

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
	static int16_t in[2 * GARA_BLOCK], out[2 * GARA_BLOCK];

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

	printf(failed ? "%d failed\n" : "all samples pass\n", failed);
	return failed != 0;
}
