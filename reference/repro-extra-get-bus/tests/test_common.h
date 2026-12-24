/* Shared PASS/FAIL harness macros for test_bms.c (chain, part 1) and its protocol core. */
#ifndef TEST_COMMON_H
#define TEST_COMMON_H

#include <stdio.h>

extern int t_failures;
extern int t_passes;
extern const char *t_current;

#define FAIL_AT(...)                                       \
    do {                                                   \
        printf("FAIL %s (line %d): ", t_current, __LINE__); \
        printf(__VA_ARGS__);                               \
        printf("\n");                                      \
        t_failures++;                                      \
        return;                                            \
    } while (0)

#define CHECK(cond)               \
    do {                          \
        if (!(cond)) {            \
            FAIL_AT("%s", #cond); \
        }                         \
    } while (0)

#define CHECK_EQ(actual, expect)                                                  \
    do {                                                                          \
        long long a_ = (long long)(actual), e_ = (long long)(expect);             \
        if (a_ != e_) {                                                           \
            FAIL_AT("%s = %lld, expected %lld", #actual, a_, e_);                 \
        }                                                                         \
    } while (0)

#define CHECK_NEAR(actual, expect, tol)                                           \
    do {                                                                          \
        double a_ = (double)(actual), e_ = (double)(expect), t_ = (double)(tol);  \
        double d_ = a_ - e_ < 0 ? e_ - a_ : a_ - e_;                              \
        if (!(d_ <= t_)) {                                                        \
            FAIL_AT("%s = %.6f, expected %.6f +- %.6f", #actual, a_, e_, t_);     \
        }                                                                         \
    } while (0)

#define PASS()                            \
    do {                                  \
        printf("PASS %s\n", t_current);   \
        t_passes++;                       \
    } while (0)

#endif