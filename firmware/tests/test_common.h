#ifndef QUAD_TEST_COMMON_H
#define QUAD_TEST_COMMON_H

#include <math.h>
#include <stdio.h>

extern int tests_pass;
extern int tests_failed;

void check_result(const char *name, int ok);
void check_value(const char *name, int ok, float measured, const char *unit, const char *limit);

static inline int nearf(float a, float b, float tol)
{
	return fabsf(a - b) <= tol;
}

void run_sample_tests(void);

#endif