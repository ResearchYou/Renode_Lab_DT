/* Host stand-in for the few Zephyr calls the PLC firmware and the field node make. The clock is
 * the twin's virtual clock in microseconds; every sleep hands the processor to the scheduler in
 * twin.c. Not a Zephyr replacement: only what these two programs use. */
#ifndef TWIN_KERNEL_H
#define TWIN_KERNEL_H

#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>

uint64_t twin_now_us(void);
void twin_sleep_us(uint64_t us);
void twin_printk(const char *fmt, ...);
void twin_vprintk(const char *fmt, va_list args);

#define ARG_UNUSED(x) (void)(x)
#define k_cycle_get_64() twin_now_us()
#define k_cycle_get_32() ((uint32_t)twin_now_us())
#define k_cyc_to_us_floor64(c) ((uint64_t)(c))
#define k_uptime_get() ((int64_t)(twin_now_us() / 1000u))
#define k_uptime_get_32() ((uint32_t)(twin_now_us() / 1000u))
#define printk twin_printk
#define vprintk twin_vprintk

typedef struct {
    uint64_t us;
} k_timeout_t;
#define K_USEC(us_) ((k_timeout_t){(uint64_t)(us_)})
#define K_MSEC(ms_) ((k_timeout_t){(uint64_t)(ms_) * 1000u})
#define K_FOREVER K_MSEC(3600000) /* longer than any run */
#define K_NO_WAIT ((k_timeout_t){0u})

static inline int32_t k_sleep(k_timeout_t t)
{
    twin_sleep_us(t.us);
    return 0;
}

static inline int32_t k_usleep(int32_t us)
{
    twin_sleep_us(us > 0 ? (uint64_t)us : 0u);
    return 0;
}

static inline int32_t k_msleep(int32_t ms)
{
    twin_sleep_us(ms > 0 ? (uint64_t)ms * 1000u : 0u);
    return 0;
}

static inline void k_busy_wait(uint32_t us)
{
    twin_sleep_us(us);
}

/* Interrupts are delivered only between two sleeps, so a lock has nothing to do. */
static inline unsigned int irq_lock(void)
{
    return 0u;
}

static inline void irq_unlock(unsigned int key)
{
    (void)key;
}

struct k_msgq {
    char *buf;
    size_t size;
    uint32_t max, head, used;
};
#define K_MSGQ_DEFINE(name, size_, max_, align_)                                                       \
    static char name##_buf[(size_) * (max_)];                                                          \
    static struct k_msgq name = {name##_buf, (size_), (max_), 0u, 0u}

static inline int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t t)
{
    (void)t;
    if (q->used == q->max) {
        return -ENOMSG;
    }
    memcpy(q->buf + (size_t)((q->head + q->used) % q->max) * q->size, data, q->size);
    q->used++;
    return 0;
}

static inline int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t t)
{
    (void)t;
    if (q->used == 0u) {
        return -ENOMSG;
    }
    memcpy(data, q->buf + (size_t)q->head * q->size, q->size);
    q->head = (q->head + 1u) % q->max;
    q->used--;
    return 0;
}

static inline void k_msgq_purge(struct k_msgq *q)
{
    q->head = 0u;
    q->used = 0u;
}

#endif
