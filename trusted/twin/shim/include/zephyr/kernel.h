/* Host stand-in for <zephyr/kernel.h>: the subset docs/TWIN.md names, on virtual time. */
#ifndef TWIN_ZEPHYR_KERNEL_H
#define TWIN_ZEPHYR_KERNEL_H

#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#define CONFIG_SYS_CLOCK_TICKS_PER_SEC 2000
#define Z_TICK_US 500
#define Z_CYC_PER_US 216

/* ticks >= 0: relative; -1: for ever; <= -2: absolute tick -2 - ticks (as Zephyr encodes it) */
typedef struct {
	int64_t ticks;
} k_timeout_t;

#define K_NO_WAIT ((k_timeout_t){0})
#define K_FOREVER ((k_timeout_t){-1})
#define K_TICKS(t) ((k_timeout_t){(int64_t)(t)})
#define K_USEC(us) K_TICKS(((int64_t)(us) <= 0) ? 0 : ((int64_t)(us) + Z_TICK_US - 1) / Z_TICK_US)
#define K_MSEC(ms) K_USEC((int64_t)(ms) * 1000)
#define K_SECONDS(s) K_MSEC((int64_t)(s) * 1000)
#define K_TIMEOUT_ABS_TICKS(t) ((k_timeout_t){-2 - (int64_t)(t)})
#define K_TIMEOUT_ABS_US(us) K_TIMEOUT_ABS_TICKS(((int64_t)(us) + Z_TICK_US - 1) / Z_TICK_US)

int32_t k_sleep(k_timeout_t timeout);
int32_t k_msleep(int32_t ms);
int32_t k_usleep(int32_t us);
void k_yield(void);

int64_t k_uptime_get(void);
uint32_t k_uptime_get_32(void);
int64_t k_uptime_ticks(void);
uint64_t k_cycle_get_64(void);
uint32_t k_cycle_get_32(void);
#define k_cyc_to_us_floor64(c) ((uint64_t)(c) / Z_CYC_PER_US)
#define k_cyc_to_us_floor32(c) ((uint32_t)((uint32_t)(c) / Z_CYC_PER_US))

/* -- threads ------------------------------------------------------------------------------- */
typedef void (*k_thread_entry_t)(void *, void *, void *);
typedef char k_thread_stack_t;
struct k_thread {
	int z_slot; /* 0: never created */
	uint32_t z_generation;
};
typedef struct k_thread *k_tid_t;

#define K_PRIO_PREEMPT(p) (p)
#define K_PRIO_COOP(p) (-16 + (p))
/* no "static" here, as in Zephyr: a tree writes "static K_THREAD_STACK_DEFINE(...)" itself */
#define K_THREAD_STACK_DEFINE(name, size) k_thread_stack_t name[1] __attribute__((unused))
#define K_THREAD_STACK_ARRAY_DEFINE(name, n, size) k_thread_stack_t name[n][1] __attribute__((unused))
#define K_KERNEL_STACK_DEFINE(name, size) K_THREAD_STACK_DEFINE(name, size)
#define K_THREAD_STACK_SIZEOF(name) ((size_t)4096)

k_tid_t k_thread_create(struct k_thread *thread, k_thread_stack_t *stack, size_t stack_size,
			k_thread_entry_t entry, void *p1, void *p2, void *p3, int prio,
			uint32_t options, k_timeout_t delay);
int k_thread_join(struct k_thread *thread, k_timeout_t timeout);
int k_thread_name_set(k_tid_t thread, const char *name);
k_tid_t k_current_get(void);

void z_static_thread(struct k_thread *thread, k_thread_entry_t entry, void *p1, void *p2, void *p3,
		     int prio, int32_t delay_ms);
#define K_THREAD_DEFINE(name, stack_size, entry, p1, p2, p3, prio, options, delay)             \
	static struct k_thread z_thread_##name;                                                \
	const k_tid_t name = &z_thread_##name;                                                 \
	static __attribute__((constructor)) void z_register_##name(void)                       \
	{                                                                                      \
		z_static_thread(&z_thread_##name, (k_thread_entry_t)(entry), (void *)(p1),     \
				(void *)(p2), (void *)(p3), (prio), (delay));                  \
	}

/* -- synchronisation ----------------------------------------------------------------------- */
struct k_mutex {
	void *z_owner;
	uint32_t z_count;
};
#define K_MUTEX_DEFINE(name) struct k_mutex name
int k_mutex_init(struct k_mutex *mutex);
int k_mutex_lock(struct k_mutex *mutex, k_timeout_t timeout);
int k_mutex_unlock(struct k_mutex *mutex);

struct k_sem {
	unsigned int z_count, z_limit;
};
#define K_SEM_DEFINE(name, initial, limit) struct k_sem name = {(initial), (limit)}
int k_sem_init(struct k_sem *sem, unsigned int initial, unsigned int limit);
int k_sem_take(struct k_sem *sem, k_timeout_t timeout);
void k_sem_give(struct k_sem *sem);
void k_sem_reset(struct k_sem *sem);
unsigned int k_sem_count_get(struct k_sem *sem);

struct k_msgq {
	size_t z_size;
	uint32_t z_max, z_used, z_head;
	char *z_buf;
};
#define K_MSGQ_DEFINE(name, msg_size, max_msgs, align)                                          \
	static char __aligned(align) z_msgq_buf_##name[(msg_size) * (max_msgs)];               \
	struct k_msgq name = {(msg_size), (max_msgs), 0, 0, z_msgq_buf_##name}
void k_msgq_init(struct k_msgq *q, char *buffer, size_t msg_size, uint32_t max_msgs);
int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t timeout);
int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t timeout);
void k_msgq_purge(struct k_msgq *q);
uint32_t k_msgq_num_used_get(struct k_msgq *q);

#endif
