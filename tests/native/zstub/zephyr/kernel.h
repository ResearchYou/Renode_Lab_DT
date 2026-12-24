/* Just enough of Zephyr's interface to compile the trusted node and the station glue on a host
 * and call their functions one at a time. Threads and interrupts never run; time is
 * stub_now_us, which a test sets. */
#ifndef QN_ZSTUB_KERNEL_H
#define QN_ZSTUB_KERNEL_H

#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define BIT(n) (1UL << (n))
#define ARG_UNUSED(x) (void)(x)
#define K_NO_WAIT 0
#define K_FOREVER (-1)
#define K_SEM_MAX_LIMIT 0x7fffffff
#define K_THREAD_STACK_DEFINE(name, size) static char name[size]
#define K_THREAD_STACK_SIZEOF(name) sizeof(name)
#define DT_NODELABEL(x) 0
#define DEVICE_DT_GET(x) (&stub_device)
#define IRQ_CONNECT(line, prio, isr, arg, flags) ((void)(isr))

struct device { int unused; };
struct k_thread { int unused; };
struct k_sem { int count; };
struct k_msgq { char *buf; size_t size; unsigned int max, used; };

static const struct device stub_device __attribute__((unused));
static uint64_t stub_now_us;
static uint8_t stub_tx[4096] __attribute__((unused));
static size_t stub_tx_len __attribute__((unused));

#define K_MSGQ_DEFINE(name, sz, n, align) \
    static char name##_buf[(sz) * (n)];   \
    static struct k_msgq name = {name##_buf, (sz), (n), 0}

#define S static inline __attribute__((unused))
S uint64_t k_cycle_get_64(void) { return stub_now_us; }
S uint64_t k_cyc_to_us_floor64(uint64_t c) { return c; }
S int k_msgq_put(struct k_msgq *q, const void *m, int t)
{
    (void)t;
    if (q->used == q->max) {
        return -1;
    }
    memcpy(q->buf + q->size * q->used++, m, q->size);
    return 0;
}
S int k_msgq_get(struct k_msgq *q, void *m, int t)
{
    (void)t;
    if (q->used == 0) {
        return -1;
    }
    memcpy(m, q->buf, q->size);
    q->used--;
    memmove(q->buf, q->buf + q->size, q->size * q->used);
    return 0;
}
S int32_t k_usleep(int32_t us) { stub_now_us += (uint64_t)us; return 0; }
S int32_t k_msleep(int32_t ms) { return k_usleep(ms * 1000); }
S void k_sem_init(struct k_sem *s, int c, int l) { (void)l; s->count = c; }
S void k_sem_give(struct k_sem *s) { s->count++; }
S int k_sem_take(struct k_sem *s, int t) { (void)t; s->count--; return 0; }
S unsigned int irq_lock(void) { return 0; }
S void irq_unlock(unsigned int k) { (void)k; }
S void irq_enable(int l) { (void)l; }
S bool device_is_ready(const struct device *d) { (void)d; return true; }
S void uart_poll_out(const struct device *d, uint8_t b)
{
    (void)d;
    if (stub_tx_len < sizeof(stub_tx)) {
        stub_tx[stub_tx_len++] = b;
    }
}
S int uart_irq_update(const struct device *d) { (void)d; return 0; }
S int uart_irq_is_pending(const struct device *d) { (void)d; return 0; }
S int uart_irq_rx_ready(const struct device *d) { (void)d; return 0; }
S int uart_fifo_read(const struct device *d, uint8_t *b, int n) { (void)d; (void)b; (void)n; return 0; }
S void uart_irq_rx_enable(const struct device *d) { (void)d; }
S void uart_irq_callback_user_data_set(const struct device *d,
                                       void (*cb)(const struct device *, void *), void *u)
{ (void)d; (void)cb; (void)u; }
S void k_thread_create(struct k_thread *t, char *st, size_t n, void (*f)(void *, void *, void *),
                       void *a, void *b, void *c, int prio, int opt, int delay)
{ (void)t; (void)st; (void)n; (void)f; (void)a; (void)b; (void)c; (void)prio; (void)opt; (void)delay; }
#define vsnprintk vsnprintf
#define snprintk snprintf
#define printk printf
#undef S

#endif
