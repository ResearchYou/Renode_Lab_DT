/* The measuring supervisor (SPEC section 9): a program of its own in the smoke's build and
 * bench. It runs its own small functions in user threads on ps_plugin_stack, in one struct
 * k_thread, with the smoke's memory domain; times go to the MARK register (marks.log), counts
 * and return codes to the console ("MEAS" lines). The jobs of the plan stay unanswered, so the
 * log is not judged. -DPS_MEASURE_F builds part f (the writing loop) alone.
 */
#include <zephyr/kernel.h>
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>
#include <zephyr/sys/printk.h>
#include <string.h>
#include "ps.h"

#define MARK(tag, n) (*(volatile uint32_t *)0x50000078u = ((uint32_t)(tag) << 24) | (n))

extern uint32_t ps_neighbour[];
extern uint32_t ps_far;
extern struct k_sem ps_forbidden_sem;

static K_SEM_DEFINE(fault_sem, 0, 1);
static struct k_thread thread;
static struct k_mem_domain domain, domain_far;
static struct ps_fault last;
static volatile uint32_t faults;

int32_t ps_command(void)
{
	return 500;
}

void ps_on_fault(const struct ps_fault *f)
{
	last = *f;
	MARK(9, faults);
	faults++;
	k_sem_give(&fault_sem);
}

/* ---- what runs in the user thread: it may touch its stack and the scratch data ---- */
#ifdef PS_MEASURE_F
static void scratch_loop(void *bytes, void *b, void *c)
{
	volatile uint8_t *s = bytes;
	volatile uint32_t *passes = (volatile uint32_t *)((uint8_t *)bytes + PS_SCRATCH_LEN);

	for (uint32_t n = 1;; n++) {
		for (int i = 0; i < PS_SCRATCH_LEN; i++) {
			s[i] = (uint8_t)(i + n);
		}
		*passes = n;
	}
}
#else
static void write_word(void *word, void *b, void *c)
{
	*(volatile uint32_t *)word = 0xbad00000u;
}

static void spin(void *count, void *b, void *c)
{
	for (;;) {
		(*(volatile uint32_t *)count)++;
	}
}

static void sleep_long(void *a, void *b, void *c)
{
	k_sleep(K_SECONDS(10));
}

static __noinline uint32_t recurse(uint32_t depth, bool sleep)
{
	volatile uint8_t pad[32];

	for (int i = 0; i < 32; i++) {
		pad[i] = (uint8_t)depth;
	}
	if (sleep) {
		k_sleep(K_USEC(500));
	}
	if (depth > 100000u) { /* never reached: the stack ends long before */
		return 0;
	}
	return recurse(depth + 1, sleep) + pad[depth & 31u];
}

static void overflow(void *sleep, void *b, void *c)
{
	(void)recurse(0, sleep != NULL);
}

static void give(void *sem, void *b, void *c)
{
	k_sem_give(sem);
}

static void write_hundred(void *word, void *b, void *c)
{
	for (uint32_t i = 0; i < 100; i++) {
		*(volatile uint32_t *)word = i;
	}
}
#endif

/* ---- the supervisor ---- */
struct codes {
	uint32_t create, add, take, join;
	int last_add, last_take, last_join;
};

/* Create, put in the domain and start; a wrong return value is counted. */
static void start(struct k_mem_domain *d, k_thread_entry_t entry, void *arg, struct codes *c)
{
	k_tid_t tid = k_thread_create(&thread, ps_plugin_stack,
				      K_THREAD_STACK_SIZEOF(ps_plugin_stack), entry, arg, NULL,
				      NULL, 5, K_USER, K_FOREVER);
	int rc = k_mem_domain_add_thread(d, &thread);

	if (tid != &thread) {
		c->create++;
	}
	if (rc != 0) {
		c->add++;
		c->last_add = rc;
	}
	k_thread_start(&thread);
}

#ifndef PS_MEASURE_F
static void dead(struct codes *c, k_timeout_t timeout)
{
	int rc = k_thread_join(&thread, timeout);

	if (rc != 0) {
		c->join++;
		c->last_join = rc;
		k_thread_abort(&thread);
	}
}

static void await_fault(struct codes *c)
{
	int rc = k_sem_take(&fault_sem, K_MSEC(500));

	if (rc != 0) {
		c->take++;
		c->last_take = rc;
	}
	dead(c, K_MSEC(10));
}

static void report(const char *part, int n, uint32_t before, const struct codes *c)
{
	printk("MEAS %s n=%d faults=%u create_bad=%u add_bad=%u(%d) take_bad=%u(%d) "
	       "join_bad=%u(%d)\n", part, n, faults - before, c->create, c->add, c->last_add,
	       c->take, c->last_take, c->join, c->last_join);
}
#endif

static void domains_setup(void)
{
	static struct k_mem_partition scratch = {.attr = K_MEM_PARTITION_P_RW_U_RW};
	static struct k_mem_partition far = {.attr = K_MEM_PARTITION_P_RW_U_RW};
	struct k_mem_partition *parts[] = {&z_libc_partition, &scratch, &far};

	scratch.start = (uintptr_t)ps_scratch;
	scratch.size = ps_region_size(PS_SCRATCH_LEN);
	far.start = (uintptr_t)&ps_far;
	far.size = ps_region_size(sizeof(ps_far));
	int rc = k_mem_domain_init(&domain, 2, parts);
	int rc_far = k_mem_domain_init(&domain_far, 3, parts);

	printk("MEAS domain_init rc=%d far rc=%d far=0x%x+%u\n", rc, rc_far,
	       (uint32_t)far.start, (uint32_t)far.size);
}

#ifdef PS_MEASURE_F
void ps_supervisor(void)
{
	struct codes c = {0};

	domains_setup();
	MARK(8, 0);
	start(&domain, scratch_loop, ps_scratch, &c);
	k_sleep(K_SECONDS(2));
	k_thread_abort(&thread);
	MARK(8, 1);
	printk("MEAS f passes=%u faults=%u create_bad=%u add_bad=%u(%d)\n",
	       *(volatile uint32_t *)(ps_scratch + PS_SCRATCH_LEN), faults, c.create, c.add,
	       c.last_add);
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
#else
/* The eight words under the stack object (the last one is the watched word). The supervisor
 * fills them before an overflow, so one TOUCH per fill is its own, and prints them after. */
#define UNDER ((volatile uint32_t *)((uintptr_t)ps_plugin_stack - 32))

static void under_fill(void)
{
	for (int i = 0; i < 7; i++) {
		UNDER[i] = 0x5e5e5e5eu;
	}
	UNDER[7] = 0xbe10be10u;
}

void ps_supervisor(void)
{
	volatile uint32_t *count = (volatile uint32_t *)ps_scratch;
	struct codes c;
	uint32_t before;

	domains_setup();

	/* a: a forbidden write, 100 times on the same struct k_thread and stack */
	memset(&c, 0, sizeof(c));
	before = faults;
	printk("MEAS begin a\n");
	for (int i = 0; i < 100; i++) {
		MARK(10, i);
		start(&domain, write_word, ps_neighbour, &c);
		await_fault(&c);
	}
	report("a", 100, before, &c);

	/* b: k_thread_abort of a spinning lower-priority thread, then of a sleeping one */
	memset(&c, 0, sizeof(c));
	before = faults;
	uint32_t ran = 0, slept = 0;

	for (int i = 0; i < 20; i++) {
		*count = 0;
		start(&domain, spin, (void *)count, &c);
		k_sleep(K_TICKS(2));
		ran += *count != 0;
		MARK(20, i);
		k_thread_abort(&thread);
		MARK(21, i);
		dead(&c, K_NO_WAIT);
	}
	for (int i = 0; i < 20; i++) {
		char state[32];

		start(&domain, sleep_long, NULL, &c);
		k_sleep(K_TICKS(2));
		k_thread_state_str(&thread, state, sizeof(state));
		slept += strstr(state, "sleeping") != NULL;
		MARK(22, i);
		k_thread_abort(&thread);
		MARK(23, i);
		dead(&c, K_NO_WAIT);
	}
	/* one more create on the stack of the last aborted thread */
	*count = 0;
	start(&domain, spin, (void *)count, &c);
	k_sleep(K_TICKS(2));
	printk("MEAS b spun=%u slept=%u after_last_abort_ran=%d\n", ran, slept, *count != 0);
	k_thread_abort(&thread);
	report("b", 41, before, &c);

	/* c: recursion over the end of the user stack, without and with a sleep in it */
	for (int sleeping = 0; sleeping < 2; sleeping++) {
		memset(&c, 0, sizeof(c));
		before = faults;
		printk("MEAS begin c sleep=%d\n", sleeping);
		for (int i = 0; i < 20; i++) {
			under_fill();
			MARK(30 + sleeping, i);
			start(&domain, overflow, sleeping ? &c : NULL, &c);
			await_fault(&c);
			printk("MEAS c sleep=%d i=%d reason=%u addr=0x%x tid=0x%x below=0x%08x\n",
			       sleeping, i, last.reason, (uint32_t)last.address,
			       (uint32_t)(uintptr_t)last.thread, UNDER[7]);
			printk("MEAS under sleep=%d i=%d %08x %08x %08x %08x %08x %08x %08x %08x\n",
			       sleeping, i, UNDER[0], UNDER[1], UNDER[2], UNDER[3], UNDER[4], UNDER[5],
			       UNDER[6], UNDER[7]);
		}
		report(sleeping ? "c-sleep" : "c-nosleep", 20, before, &c);
	}
	printk("MEAS c stack=0x%x supervisor alive\n", (uint32_t)(uintptr_t)ps_plugin_stack);

	/* d: give a semaphore that was never granted */
	memset(&c, 0, sizeof(c));
	before = faults;
	printk("MEAS begin d\n");
	for (int i = 0; i < 10; i++) {
		MARK(40, i);
		start(&domain, give, &ps_forbidden_sem, &c);
		await_fault(&c);
		printk("MEAS d i=%d reason=%u addr=0x%x count=%u\n", i, last.reason,
		       (uint32_t)last.address, k_sem_count_get(&ps_forbidden_sem));
	}
	report("d", 10, before, &c);

	/* e: 100 allowed writes into a watched word */
	memset(&c, 0, sizeof(c));
	before = faults;
	MARK(50, 0);
	start(&domain_far, write_hundred, &ps_far, &c);
	dead(&c, K_MSEC(100));
	MARK(50, 1);
	printk("MEAS e far=%u\n", ps_far);
	report("e", 100, before, &c);

	printk("MEAS done\n");
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
#endif
