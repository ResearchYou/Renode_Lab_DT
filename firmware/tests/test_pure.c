/* HelioCharge sample host suite: 20 known answers for the pure functions of hc.h.  The grader's
 * suite asks the same functions about every judged corner and draws new inputs each run.
 * Build and run with firmware/tests/run.sh [FILE.c]. */
#include <stdio.h>
#include <stdlib.h>

#include "hc.h"

static int passed, failed;

static void result(const char *name, int ok, const char *got)
{
	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: %s\n", name, got);
	}
}

static void value(const char *name, int got, int lo, int hi)
{
	char text[64];

	snprintf(text, sizeof text, "returned %d", got);
	result(name, got >= lo && got <= hi, text);
}

/* One step from duty with *dir = last; the duty may be lo or also, *dir must be want (0: any). */
static void step(const char *name, int v0, int i0, int v1, int i1, int duty, int last,
		 int lo, int also, int want)
{
	char text[64];
	int dir = last;
	int got = hc_step(v0, i0, v1, i1, duty, &dir, 10);

	snprintf(text, sizeof text, "returned %d, *dir %d", got, dir);
	result(name, (got == lo || got == also) && (dir == 1 || dir == -1) &&
	       (want == 0 || dir == want), text);
}

int main(void)
{
	int mv[64], ma[64], n;

	setvbuf(stdout, NULL, _IOLBF, 0);

	/* counts: 4095 is full scale, and the nearest unit, not the one below */
	value("counts of nothing", hc_counts_to_mv(0, 60000), 0, 0);
	value("counts of full scale", hc_counts_to_mv(4095, 60000), 60000, 60000);
	value("counts rounds to the nearest", hc_counts_to_mv(1, 60000), 15, 15);
	value("counts divides by 4095", hc_counts_to_mv(2048, 20000), 10002, 10002);
	/* power: milliwatts, half up, and 60 V times 2 A fits */
	value("power half goes up", hc_power_mw(12500, 1), 13, 13);
	value("power below half goes down", hc_power_mw(12499, 1), 12, 12);
	value("power at full scale", hc_power_mw(60000, 2000), 120000, 120000);
	/* mean: within 1 mW of the exact mean, whatever the order of rounding */
	mv[0] = 27000;
	ma[0] = 1400;
	value("mean of one", hc_mean_power_mw(mv, ma, 1), 37800, 37800);
	mv[0] = 1999;
	mv[1] = 2999;
	ma[0] = ma[1] = 1;
	value("mean does not lose the fractions", hc_mean_power_mw(mv, ma, 2), 2, 3);
	for (n = 0; n < 64; n++) {
		mv[n] = 60000;
		ma[n] = 2000;
	}
	value("mean of 64 at full scale fits", hc_mean_power_mw(mv, ma, 64), 119999, 120001);
	/* step: more power, go on; less, turn; *dir says where you went */
	step("step goes on when the power rose", 27000, 1200, 26500, 1250, 500, 1, 510, 510, 1);
	step("step turns when the power fell", 27000, 1200, 26500, 1180, 500, 1, 490, 490, -1);
	step("step goes on downwards", 25000, 1300, 25500, 1290, 500, -1, 490, 490, -1);
	/* the ends: inward when asked, never outside */
	step("step leaves the upper end", 25000, 1300, 25500, 1290, 950, -1, 940, 940, -1);
	step("step stays in range at the top", 27000, 1200, 26500, 1250, 950, 1, 950, 940, 0);
	step("step leaves the lower end", 27000, 1200, 26500, 1250, 0, 1, 10, 10, 1);
	/* the hold starts at 14400 and ends below 14200 */
	value("stage stays bulk below 14400", hc_charge_stage(HC_BULK, 14399), HC_BULK, HC_BULK);
	value("stage holds from 14400", hc_charge_stage(HC_BULK, 14400), HC_ABSORB, HC_ABSORB);
	value("stage still holds at 14200", hc_charge_stage(HC_ABSORB, 14200), HC_ABSORB,
	      HC_ABSORB);
	value("stage lets go below 14200", hc_charge_stage(HC_ABSORB, 14199), HC_BULK, HC_BULK);

	printf("%d passed, %d failed\n", passed, failed);
	return failed ? 1 : 0;
}
