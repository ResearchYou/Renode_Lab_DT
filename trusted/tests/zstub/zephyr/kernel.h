/* The Zephyr names the flight software uses. The native tests run uplink.c and logbook.c with
 * them; test_trees_compile.py only type-checks the other files, so most are declarations.
 * test_mutexes_held counts the mutexes held.
 * Interrupts are a lock depth: test_irq_window() runs whatever is pending when it reaches 0. */
#ifndef ZSTUB_KERNEL_H
#define ZSTUB_KERNEL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct k_spinlock { int unused; };
typedef int k_spinlock_key_t;
struct k_sem { int count; };
struct k_mutex { int count; };
struct k_msgq { int count; };

k_spinlock_key_t k_spin_lock(struct k_spinlock *l);
void k_spin_unlock(struct k_spinlock *l, k_spinlock_key_t key);
bool k_is_in_isr(void);
unsigned int irq_lock(void);
void irq_unlock(unsigned int key);

static inline int k_sem_init(struct k_sem *s, unsigned int c, unsigned int m)
{
    (void)m;
    s->count = (int)c;
    return 0;
}
static inline void k_sem_give(struct k_sem *s) { s->count++; }
static inline int k_sem_take(struct k_sem *s, int t)
{
    (void)t;
    if (s->count == 0) {
        return -1;
    }
    s->count--;
    return 0;
}
extern int test_mutexes_held;
static inline int k_mutex_lock(struct k_mutex *m, int t)
{
    (void)t;
    m->count++;
    test_mutexes_held++;
    return 0;
}
static inline int k_mutex_unlock(struct k_mutex *m)
{
    m->count--;
    test_mutexes_held--;
    return 0;
}
static inline int k_msgq_put(struct k_msgq *q, const void *d, int t)
{
    (void)d;
    (void)t;
    return q->count++ * 0;
}
static inline int k_msgq_get(struct k_msgq *q, void *d, int t)
{
    (void)q;
    (void)d;
    (void)t;
    return -1;
}

#define K_MUTEX_DEFINE(n) struct k_mutex n
#define K_MSGQ_DEFINE(n, size, len, align) struct k_msgq n
#define K_NO_WAIT 0
#define K_FOREVER (-1)
#define K_MSEC(x) (x)
#define ARG_UNUSED(x) (void)(x)

/* Declarations only, for the type check. */
#define K_SEM_DEFINE(n, initial, limit) struct k_sem n
#define K_THREAD_DEFINE(n, stack, entry, p1, p2, p3, prio, options, delay) \
    void *const n = (void *)(entry)
#define K_TIMEOUT_ABS_MS(t) ((int)(t))
#define K_IDLE_PRIO 15
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
struct k_thread { struct { signed char prio; } base; };
struct k_thread *k_current_get(void);
const char *k_thread_name_get(struct k_thread *thread);
void k_yield(void);
void k_sem_reset(struct k_sem *s);
int k_msleep(int ms);
int k_sleep(int timeout);
void k_busy_wait(unsigned int us);
long long k_uptime_get(void);
uint32_t k_uptime_get_32(void);
uint32_t k_cycle_get_32(void);
#endif
