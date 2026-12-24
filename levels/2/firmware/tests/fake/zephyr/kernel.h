/* Host stand-in for the Zephyr calls of transact.c and sched.c. The clock is the test's: it moves
 * only when somebody sleeps or the fake bus takes time. */
#ifndef FAKE_KERNEL_H
#define FAKE_KERNEL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

extern uint64_t fake_now_us;

typedef struct {
    uint64_t us;
} k_timeout_t;

#define ARG_UNUSED(x) (void)(x)
#define K_USEC(us_) ((k_timeout_t){(uint64_t)(us_)})
#define K_MSEC(ms_) ((k_timeout_t){(uint64_t)(ms_) * 1000u})
#define k_cycle_get_64() fake_now_us
#define k_cyc_to_us_floor64(c) ((uint64_t)(c))
#define k_uptime_get() ((int64_t)(fake_now_us / 1000u))
#define k_uptime_get_32() ((uint32_t)(fake_now_us / 1000u))
#define printk(...) ((void)0)

static inline int32_t k_usleep(int32_t us)
{
    fake_now_us += us > 0 ? (uint64_t)us : 0u;
    return 0;
}

static inline int32_t k_msleep(int32_t ms)
{
    return k_usleep(ms * 1000);
}

static inline int32_t k_sleep(k_timeout_t t)
{
    fake_now_us += t.us;
    return 0;
}

#endif
