/* Host stand-in for the few Zephyr calls the PressGuard node programs use (tools/hostsim). */
#ifndef HOSTSIM_KERNEL_H
#define HOSTSIM_KERNEL_H
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define ARG_UNUSED(x) (void)(x)
#define printk hs_printk
#define vsnprintk vsnprintf
#define snprintk snprintf
#define BIT(n) (1u << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define __ASSERT(cond, ...) (void)(cond)
#define __aligned(n) __attribute__((aligned(n)))

typedef struct {
    int64_t us; /* -1 = forever */
} k_timeout_t;
#define K_USEC(n) ((k_timeout_t){(int64_t)(n)})
#define K_MSEC(n) ((k_timeout_t){(int64_t)(n) * 1000})
#define K_SECONDS(n) ((k_timeout_t){(int64_t)(n) * 1000000})
#define K_NO_WAIT ((k_timeout_t){0})
#define K_FOREVER ((k_timeout_t){-1})

typedef void (*k_thread_entry_t)(void *, void *, void *);
typedef void *k_tid_t;
struct k_thread {
    int unused;
};
#define K_THREAD_STACK_DEFINE(name, size) uint8_t name[1]
#define K_THREAD_STACK_SIZEOF(name) 0u
#define K_PRIO_PREEMPT(n) (n)
#define K_PRIO_COOP(n) (-(n))
k_tid_t hs_thread_create(k_thread_entry_t entry, void *a, void *b, void *c, k_timeout_t delay);
#define k_thread_create(t, stack, size, entry, a, b, c, prio, opt, delay) \
    ((void)(t), (void)(stack), hs_thread_create(entry, a, b, c, delay))
#define K_THREAD_DEFINE(name, size, entry, a, b, c, prio, opt, delay) \
    __attribute__((constructor)) static void name##_ctor(void) { hs_static_thread(entry, a, b, c, delay); }

struct k_msgq {
    char *buf;
    size_t size;
    uint32_t max;
    uint32_t head;
    uint32_t used;
};
void k_msgq_init(struct k_msgq *q, char *buf, size_t size, uint32_t max);
int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t t);
int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t t);

struct k_timer {
    void (*expiry)(struct k_timer *);
    void (*stop)(struct k_timer *);
    void *user_data;
};
#define K_TIMER_DEFINE(name, exp, st) struct k_timer name = {exp, st, 0}
void k_timer_init(struct k_timer *t, void (*e)(struct k_timer *), void (*s)(struct k_timer *));
void k_timer_start(struct k_timer *t, k_timeout_t d, k_timeout_t p);

struct k_work {
    void (*fn)(struct k_work *);
    bool queued;
};
void k_work_init(struct k_work *w, void (*fn)(struct k_work *));
int k_work_submit(struct k_work *w);

int32_t k_usleep(int32_t us);
int32_t k_msleep(int32_t ms);
int32_t k_sleep(k_timeout_t t);
void k_yield(void);
uint64_t k_cycle_get_64(void);
uint32_t k_cycle_get_32(void);
int64_t k_uptime_get(void);
uint32_t k_uptime_get_32(void);
/* 168 MHz core clock */
static inline uint64_t k_cyc_to_us_floor64(uint64_t c) { return c / 168u; }
static inline uint64_t k_cyc_to_ms_floor64(uint64_t c) { return c / 168000u; }
void hs_printk(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static inline unsigned int irq_lock(void) { return 0u; }
static inline void irq_unlock(unsigned int key) { (void)key; }
#endif
