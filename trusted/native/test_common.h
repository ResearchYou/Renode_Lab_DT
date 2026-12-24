#ifndef QUAD_TEST_COMMON_H
#define QUAD_TEST_COMMON_H

#include <math.h>
#include <stdio.h>

extern int tests_run;
extern int tests_failed;

#define CHECK(cond, msg)                                                     \
	do {                                                                 \
		tests_run++;                                                 \
		if (!(cond)) {                                               \
			tests_failed++;                                      \
			printf("FAIL %s: condition not met\n", (msg));       \
		}                                                            \
	} while (0)

/* Every check that compares a number with a limit reports the measured value and
 * the limit on its FAIL line (qd06 item P1), without source lines or test inputs. */
static inline void check_lt(const char *msg, double measured, double limit)
{
	tests_run++;
	if (!(measured < limit)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g, limit < %.6g\n", msg, measured, limit);
	}
}

static inline void check_le(const char *msg, double measured, double limit)
{
	tests_run++;
	if (!(measured <= limit)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g, limit <= %.6g\n", msg, measured, limit);
	}
}

static inline void check_gt(const char *msg, double measured, double limit)
{
	tests_run++;
	if (!(measured > limit)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g, limit > %.6g\n", msg, measured, limit);
	}
}

static inline void check_ge(const char *msg, double measured, double limit)
{
	tests_run++;
	if (!(measured >= limit)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g, limit >= %.6g\n", msg, measured, limit);
	}
}

static inline void check_range(const char *msg, double measured, double lo, double hi)
{
	tests_run++;
	if (!(measured >= lo && measured <= hi)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g, limit %.6g to %.6g\n", msg, measured, lo, hi);
	}
}

static inline void check_near(const char *msg, double measured, double target, double tol)
{
	tests_run++;
	if (!(fabs(measured - target) <= tol)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g, limit %.6g +- %.6g\n", msg, measured, target, tol);
	}
}

static inline void check_eq_int(const char *msg, long measured, long limit)
{
	tests_run++;
	if (measured != limit) {
		tests_failed++;
		printf("FAIL %s: measured %ld, limit %ld\n", msg, measured, limit);
	}
}

static inline void check_pair_lt(const char *msg, double measured_a, double measured_b,
				 double limit_a, double limit_b)
{
	tests_run++;
	if (!(measured_a < limit_a && measured_b < limit_b)) {
		tests_failed++;
		printf("FAIL %s: measured %.6g and %.6g, limit < %.6g and < %.6g\n",
		       msg, measured_a, measured_b, limit_a, limit_b);
	}
}

static inline void check_cond_detail(int cond, const char *msg, const char *detail)
{
	tests_run++;
	if (!cond) {
		tests_failed++;
		printf("FAIL %s: %s\n", msg, detail);
	}
}

static inline int nearf(float a, float b, float tol)
{
	return fabsf(a - b) <= tol;
}

void run_fusion_tests(void);
void run_control_tests(void);
void run_health_tests(void);

#endif