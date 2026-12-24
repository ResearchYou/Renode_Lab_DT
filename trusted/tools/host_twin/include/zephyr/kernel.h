/* The few Zephyr calls a BMU tree uses, on the host twin's virtual clock (twin.c). */
#ifndef TWIN_KERNEL_H
#define TWIN_KERNEL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define ARG_UNUSED(x) (void)(x)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define CONTAINER_OF(p, t, f) ((t *)((char *)(p) - offsetof(t, f)))
#ifndef MIN
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#endif

typedef struct {
	int64_t us; /* < 0: forever */
} k_timeout_t;

#define K_USEC(n) ((k_timeout_t){(int64_t)(n)})
#define K_MSEC(n) ((k_timeout_t){(int64_t)(n) * 1000})
#define K_SECONDS(n) ((k_timeout_t){(int64_t)(n) * 1000000})
#define K_NO_WAIT ((k_timeout_t){0})
#define K_FOREVER ((k_timeout_t){-1})

int64_t k_uptime_get(void);
static inline uint32_t k_uptime_get_32(void)
{
	return (uint32_t)k_uptime_get();
}
uint64_t k_cycle_get_64(void);
static inline uint32_t k_cycle_get_32(void)
{
	return (uint32_t)k_cycle_get_64();
}
#define k_cyc_to_us_floor64(c) (c)
#define k_cyc_to_us_floor32(c) ((uint32_t)(c))
int32_t k_sleep(k_timeout_t t);
static inline int32_t k_msleep(int32_t ms)
{
	return k_sleep(K_MSEC(ms));
}
static inline int32_t k_usleep(int32_t us)
{
	return k_sleep(K_USEC(us));
}
void k_busy_wait(uint32_t us);

struct k_timer;
typedef void (*k_timer_expiry_t)(struct k_timer *);
struct k_timer {
	k_timer_expiry_t fn;
	int64_t next_us;
	int64_t period_us;
	void *user_data;
	struct k_timer *link;
};
void k_timer_init(struct k_timer *t, k_timer_expiry_t fn, k_timer_expiry_t stop);
void k_timer_start(struct k_timer *t, k_timeout_t first, k_timeout_t period);
void k_timer_stop(struct k_timer *t);

struct k_spinlock {
	int unused;
};
typedef int k_spinlock_key_t;
static inline k_spinlock_key_t k_spin_lock(struct k_spinlock *l)
{
	(void)l;
	return 0;
}
static inline void k_spin_unlock(struct k_spinlock *l, k_spinlock_key_t k)
{
	(void)l;
	(void)k;
}
static inline unsigned int irq_lock(void)
{
	return 0;
}
static inline void irq_unlock(unsigned int k)
{
	(void)k;
}

#endif
