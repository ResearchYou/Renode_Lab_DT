/* The statement's worked examples and the model's host cases, on the host. Nothing here pins the
 * reference's gains or its limiter's step: the law is judged by bounds and signs only.
 */
#include <stdio.h>

#include <sc_pure.h>

#ifndef SC_LEVEL
#define SC_LEVEL 1
#endif

static int cases, bad;

static void verdict(int ok)
{
	printf("  %s\n", ok ? "PASS" : "FAIL");
	cases++;
	bad += !ok;
}

static void comm(const char *name, uint8_t code, int dir, int want_hi, int want_lo, int want_ok)
{
	int hi = -1, lo = -1;
	bool ok = sc_commutate(code, dir, &hi, &lo);
	int right = (ok == (want_ok != 0)) && (!ok || (hi == want_hi && lo == want_lo));

	printf("sc_commutate %s -> ok=%d hi=%d lo=%d", name, ok, hi, lo);
	verdict(right);
}

static void rpm(uint32_t period, uint32_t since, int32_t want)
{
	int32_t got = sc_rpm(period, since);

	printf("sc_rpm(%u, %u) -> %d", period, since, got);
	verdict(got == want);
}

static void law(const char *name, int32_t integ, int32_t err, bool hold, int32_t want_integ,
		int want_sign)
{
	struct sc_pi s = { .integ = integ };
	int d = sc_pi_step(&s, err, 0, hold);

	printf("sc_pi_step %s -> integ=%d duty=%d", name, s.integ, d);
	int right = (s.integ == want_integ) && d >= 0 && d <= 1000;
	if (want_sign != 0)
		right = right && ((d > 0) == (want_sign > 0) || (d == 0 && want_sign == 0));
	verdict(right);
}

static void integrates(int32_t integ, int32_t err)
{
	struct sc_pi s = { .integ = integ };

	(void)sc_pi_step(&s, err, 0, false);
	printf("sc_pi_step integrates from %d, error %d -> integ=%d", integ, err, s.integ);
	verdict(s.integ > integ);
}

static void limit(const char *name, int bound, int32_t ma, int32_t limit_ma, int want_sign)
{
	int got = sc_limit_step(bound, ma, limit_ma);

	printf("sc_limit_step %s -> %d", name, got);
	int right = got >= 0 && got <= 1000;
	if (want_sign > 0)
		right = right && got > bound;
	else if (want_sign < 0)
		right = right && got < bound;
	verdict(right);
}

static void stalled(uint32_t now, uint32_t last, uint32_t lim, bool want)
{
	bool got = sc_stalled(now, last, lim);

	printf("sc_stalled(%u, %u, %u) -> %s", now, last, lim, got ? "true" : "false");
	verdict(got == want);
}

int main(void)
{
	comm("code 5 forward", 5, 1, 0, 1, 1);
	comm("code 1 forward", 1, 1, 0, 2, 1);
	comm("code 3 forward", 3, 1, 1, 2, 1);
	comm("code 2 forward", 2, 1, 1, 0, 1);
	comm("code 6 forward", 6, 1, 2, 0, 1);
	comm("code 4 forward", 4, 1, 2, 1, 1);
	comm("code 3 reverse", 3, -1, 2, 1, 1);
	comm("code 0 all off", 0, 1, 0, 0, 0);
	comm("code 7 all off", 7, -1, 0, 0, 0);
	rpm(1000, 200, 5000);
	rpm(2500, 2500, 2000);
	rpm(1000, 20000, 250);
	law("duty in range, positive error", 0, 100000, false, 100000, 1);
	law("duty in range, negative error", 0, -100000, false, -100000, -1);
	law("held keeps the integral", 5000, 700, true, 5000, 0);
	integrates(5000, 700);
#if SC_LEVEL >= 2
	limit("ceiling falls", 500, 5800, 3000, -1);
	limit("ceiling rises", 500, 1000, 3000, 1);
	limit("floor rises", 300, -5800, -3000, 1);
	limit("bound in range", 0, 9000, 3000, 0);
	stalled(100000, 30000, 60000, true);
	stalled(100000, 50000, 60000, false);
	stalled(100000, 100005, 60000, false);
#endif
	printf("%d of %d passed\n", cases - bad, cases);
	return bad != 0;
}
