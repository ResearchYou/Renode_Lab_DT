#ifndef TWIN_ZEPHYR_UTIL_H
#define TWIN_ZEPHYR_UTIL_H

#include <stdint.h>

#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define CLAMP(v, lo, hi) MIN(MAX(v, lo), hi)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
#define ROUND_UP(x, a) ((((x) + ((a) - 1)) / (a)) * (a))
#define ARG_UNUSED(x) (void)(x)
#define INT_TO_POINTER(x) ((void *)(intptr_t)(x))
#define POINTER_TO_INT(x) ((int)(intptr_t)(x))
#define POINTER_TO_UINT(x) ((unsigned int)(uintptr_t)(x))
#define UINT_TO_POINTER(x) ((void *)(uintptr_t)(x))
#define BIT(n) (1UL << (n))
#ifndef __aligned
#define __aligned(n) __attribute__((aligned(n)))
#endif
#ifndef __packed
#define __packed __attribute__((packed))
#endif
#define BUILD_ASSERT(cond, ...) _Static_assert(cond, "" __VA_ARGS__)

#endif
