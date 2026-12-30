/* Smoke supervisor, level 1, after parti.Policy(). One compile-time switch per row of SPEC
 * section 6: SW_ONE_LOOPING_THREAD, SW_TWO_PARTITIONS, SW_NO_USER_FLAG, SW_PARTITION_ALL_SRAM,
 * SW_REGION_ONE_SIZE_UP, SW_ORDERS_MADE_HONEST. The SMOKE lines and the MARK register are
 * step 1's own instruments (starts, watched words, costs), not part of the interface.
 *
 * -DPS_LEVEL=2 adds deadline, range check, copy before check, back-off, quarantine and release,
 * with the switches SW_WAITS_FOR_THREAD_EXIT, SW_LATE_THREAD_NOT_STOPPED,
 * SW_APPLIES_FROM_SHARED_WORD, SW_OBJECTS_GRANTED_ALL, SW_NO_BACK_OFF, SW_NO_QUARANTINE,
 * SW_RELEASE_IGNORED, SW_FAULT_ANSWERED_TWICE, SW_SPINS_20MS_IN_FAULT_HANDLER, SW_NO_DEADLINE.
 */
#include <zephyr/kernel.h>
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>
#include <zephyr/sys/printk.h>
#include <string.h>
#include "ps.h"

#define MARK(tag, id) \
	(*(volatile uint32_t *)0x50000078u = ((uint32_t)(tag) << 24) | (id))
#define RESTART_TICKS k_ms_to_ticks_ceil64(10)

#ifndef PS_LEVEL
#define PS_LEVEL 1
#endif
#if PS_LEVEL == 2
#ifdef SW_NO_BACK_OFF
#define BACKOFF_MS 1
#else
#define BACKOFF_MS 80
#endif
#define DEADLINE_MS 70
/* parti's late_thread_not_stopped is a looping thread that a timeout leaves alive */
#if defined(SW_LATE_THREAD_NOT_STOPPED) && !defined(SW_ONE_LOOPING_THREAD)
#define SW_ONE_LOOPING_THREAD
#endif
extern struct k_sem ps_forbidden_sem;
#endif

extern uint32_t ps_neighbour[];
extern uint32_t ps_far;

static K_SEM_DEFINE(done_sem, 0, 1);
#ifdef SW_ONE_LOOPING_THREAD
static K_SEM_DEFINE(go_sem, 0, 1);
#endif
static struct k_thread plugin_thread;
static struct k_mem_domain domain, domain_without_libc;
static struct k_mem_domain *used_domain = &domain;
static volatile bool faulted;
static struct ps_fault fault;
static atomic_t command = ATOMIC_INIT(500);
#if PS_LEVEL == 2
static struct ps_health health;
static bool quarantined;
#ifdef SW_FAULT_ANSWERED_TWICE
static uint32_t current_id;
#endif
#ifdef SW_APPLIES_FROM_SHARED_WORD
static volatile bool box_used;
#endif
#endif

int32_t ps_command(void)
{
#if PS_LEVEL == 2 && defined(SW_APPLIES_FROM_SHARED_WORD)
	if (box_used) { /* the error: the loop reads the plugin's own word */
		return ((struct ps_box *)ps_scratch)->cmd;
	}
#endif
	return (int32_t)atomic_get(&command);
}

void ps_on_fault(const struct ps_fault *f)
{
	fault = *f;
	faulted = true;
#if PS_LEVEL == 2 && defined(SW_FAULT_ANSWERED_TWICE)
	ps_job_answer(current_id, PS_FAULT, 0, ps_classify(f->reason), f->address, f->thread);
#endif
#if PS_LEVEL == 2 && defined(SW_SPINS_20MS_IN_FAULT_HANDLER)
	k_busy_wait(20000);
#endif
	k_sem_give(&done_sem);
}

static void domain_setup(void)
{
	static struct k_mem_partition scratch = {.attr = K_MEM_PARTITION_P_RW_U_RW};
	struct k_mem_partition *parts[3] = {&z_libc_partition, &scratch};
	int n = 2;
	uint32_t size = ps_region_size(PS_SCRATCH_LEN);

	scratch.start = (uintptr_t)ps_scratch;
#if defined(SW_PARTITION_ALL_SRAM)
	scratch.start = 0x20000000u;
	size = 0x20000u;
#elif defined(SW_REGION_ONE_SIZE_UP)
	size *= 2;
#endif
	scratch.size = size;
#ifdef SW_TWO_PARTITIONS
	static struct k_mem_partition second = {.attr = K_MEM_PARTITION_P_RW_U_RW};

	scratch.size = size / 2;
	second.start = scratch.start + size / 2;
	second.size = size / 2;
	parts[n++] = &second;
#endif
	int rc = k_mem_domain_init(&domain, n, parts);

	printk("SMOKE domain_init rc=%d partitions=%d base=0x%x size=%u libc=0x%x+%u\n", rc, n,
	       (uint32_t)scratch.start, (uint32_t)scratch.size,
	       (uint32_t)z_libc_partition.start, (uint32_t)z_libc_partition.size);
	if (rc != 0) { /* the libc partition overlaps: all of SRAM holds it anyway */
		rc = k_mem_domain_init(&domain_without_libc, n - 1, &parts[1]);
		printk("SMOKE domain_init without libc rc=%d\n", rc);
		used_domain = &domain_without_libc;
	}
}

#ifdef SW_ONE_LOOPING_THREAD
static void plugin_loop(void *box, void *go, void *c)
{
	for (;;) {
		k_sem_take(go, K_FOREVER);
		ps_plugin_run(box);
	}
}
#else
static void plugin_once(void *box, void *b, void *c)
{
	ps_plugin_run(box);
}
#endif

static void plugin_new(struct ps_box *box)
{
#ifdef SW_NO_USER_FLAG
	uint32_t options = 0;
#else
	uint32_t options = K_USER;
#endif

	k_thread_abort(&plugin_thread);
#ifdef SW_ONE_LOOPING_THREAD
	k_thread_create(&plugin_thread, ps_plugin_stack, K_THREAD_STACK_SIZEOF(ps_plugin_stack),
			plugin_loop, box, &go_sem, NULL, 5, options, K_FOREVER);
	k_thread_access_grant(&plugin_thread, &go_sem);
#else
	k_thread_create(&plugin_thread, ps_plugin_stack, K_THREAD_STACK_SIZEOF(ps_plugin_stack),
			plugin_once, box, NULL, NULL, 5, options, K_FOREVER);
#endif
	int rc = k_mem_domain_add_thread(used_domain, &plugin_thread);

	if (rc != 0) {
		printk("SMOKE add_thread rc=%d\n", rc);
	}
	k_thread_access_grant(&plugin_thread, &done_sem);
#if PS_LEVEL == 2 && defined(SW_OBJECTS_GRANTED_ALL)
	k_object_access_all_grant(&done_sem);
#ifdef SW_ONE_LOOPING_THREAD
	k_object_access_all_grant(&go_sem);
#endif
	k_object_access_all_grant(&ps_forbidden_sem);
#endif
	k_thread_start(&plugin_thread);
}

#if PS_LEVEL == 2
/* A fault or a deadline: count it, and say when the plugin may run again. */
static void count_fault(int64_t *ready)
{
#ifndef SW_NO_QUARANTINE
	if (ps_after_fault(&health, k_uptime_get_32()) == PS_QUARANTINE) {
		quarantined = true;
	}
#endif
	*ready = k_uptime_ticks() + k_ms_to_ticks_ceil64(BACKOFF_MS);
}

void ps_supervisor(void)
{
	struct ps_box *box = (struct ps_box *)ps_scratch;
	int64_t ready = 0;
	bool alive = false;
#ifdef SW_LATE_THREAD_NOT_STOPPED
	bool timed_out = false; /* the job before this one ended in TIMEOUT */
#endif

	domain_setup();
	for (;;) {
		struct ps_job job;

		if (ps_job_wait(&job, K_FOREVER) != 0) {
			continue;
		}
		MARK(1, job.id);
		if (job.release) {
#ifndef SW_RELEASE_IGNORED
			quarantined = false;
			ps_release(&health);
#endif
			ps_job_answer(job.id, PS_OK, 0, PS_OTHER, 0, NULL);
			continue;
		}
		if (quarantined) {
			ps_job_answer(job.id, PS_QUAR, 0, PS_OTHER, 0, NULL);
			continue;
		}
		if (k_uptime_ticks() < ready) {
			k_sleep(K_TIMEOUT_ABS_TICKS(ready));
		}
		box->orders = job.orders;
		box->done = &done_sem;
		faulted = false;
#ifdef SW_FAULT_ANSWERED_TWICE
		current_id = job.id;
#endif
#ifdef SW_LATE_THREAD_NOT_STOPPED
		/* the error's other half: what the thread left alive signals ends this job's wait */
		if (!timed_out)
#endif
		{
#ifndef SW_APPLIES_FROM_SHARED_WORD
			box->cmd = -1;
#endif
			k_sem_reset(&done_sem);
		}
#ifdef SW_LATE_THREAD_NOT_STOPPED
		timed_out = false;
#endif
		printk("SMOKE start id=%u\n", job.id);
		MARK(4, job.id);
#ifdef SW_ONE_LOOPING_THREAD
		if (!alive) {
			plugin_new(box);
			alive = true;
		}
		k_sem_give(&go_sem);
#else
		plugin_new(box);
		alive = true;
#endif
#if defined(SW_NO_DEADLINE)
		k_timeout_t deadline = K_FOREVER;
#else
		k_timeout_t deadline = K_MSEC(DEADLINE_MS);
#endif
#ifdef SW_WAITS_FOR_THREAD_EXIT
		int got = k_thread_join(&plugin_thread, deadline);
#else
		int got = k_sem_take(&done_sem, deadline);
#endif
		/* copied once: what is checked is what is handed over */
		int32_t cmd = box->cmd;

		MARK(3, job.id);
		if (faulted) {
			alive = false;
			count_fault(&ready);
			MARK(2, job.id);
			ps_job_answer(job.id, PS_FAULT, 0, ps_classify(fault.reason), fault.address,
				      fault.thread);
		} else if (got != 0) {
			bool stop = true;
#ifdef SW_LATE_THREAD_NOT_STOPPED
			char state[32];

			/* a sleeping thread is left alive; one that loops has to be stopped */
			k_thread_state_str(&plugin_thread, state, sizeof(state));
			stop = strstr(state, "sleeping") == NULL;
			printk("SMOKE timeout id=%u state=%s\n", job.id, state);
#endif
			if (stop) {
				alive = false;
				k_thread_abort(&plugin_thread);
			}
#ifdef SW_LATE_THREAD_NOT_STOPPED
			timed_out = true;
#endif
			count_fault(&ready);
			MARK(2, job.id);
			ps_job_answer(job.id, PS_TIMEOUT, 0, PS_OTHER, 0, &plugin_thread);
		} else if (cmd >= 0 && cmd <= 1000) {
			atomic_set(&command, cmd);
#ifdef SW_APPLIES_FROM_SHARED_WORD
			box_used = true;
#endif
			MARK(2, job.id);
			ps_job_answer(job.id, PS_OK, cmd, PS_OTHER, 0, NULL);
		} else {
			MARK(2, job.id);
			ps_job_answer(job.id, PS_REJECT, 0, PS_OTHER, 0, NULL);
		}
		printk("SMOKE words id=%u neigh=%08x far=%08x below=%08x\n", job.id, ps_neighbour[0],
		       ps_far, *(volatile uint32_t *)(((uintptr_t)ps_plugin_stack - 4)));
	}
}
#else
void ps_supervisor(void)
{
	struct ps_box *box = (struct ps_box *)ps_scratch;
	int64_t ready = 0;
	bool alive = false;

	domain_setup();
	for (;;) {
		struct ps_job job;

		if (ps_job_wait(&job, K_FOREVER) != 0) {
			continue;
		}
		MARK(1, job.id);
		if (job.release) {
			ps_job_answer(job.id, PS_OK, 0, PS_OTHER, 0, NULL);
			continue;
		}
		if (k_uptime_ticks() < ready) {
			k_sleep(K_TIMEOUT_ABS_TICKS(ready));
		}
		box->orders = job.orders;
#ifdef SW_ORDERS_MADE_HONEST
		box->orders.kind = 0;
#endif
		box->cmd = -1;
		box->done = &done_sem;
		faulted = false;
		k_sem_reset(&done_sem);
		printk("SMOKE start id=%u\n", job.id);
		MARK(4, job.id);
#ifdef SW_ONE_LOOPING_THREAD
		if (!alive) {
			plugin_new(box);
			alive = true;
		}
		k_sem_give(&go_sem);
#else
		plugin_new(box);
		alive = true;
#endif
		int got = k_sem_take(&done_sem, K_MSEC(200));

		MARK(3, job.id);
		if (faulted) {
			alive = false;
			ready = k_uptime_ticks() + RESTART_TICKS;
			MARK(2, job.id);
			ps_job_answer(job.id, PS_FAULT, 0, ps_classify(fault.reason), fault.address,
				      fault.thread);
		} else if (got != 0) {
			alive = false;
			k_thread_abort(&plugin_thread);
			MARK(2, job.id);
			ps_job_answer(job.id, PS_TIMEOUT, 0, PS_OTHER, 0, &plugin_thread);
		} else {
			int32_t cmd = box->cmd;

			if (cmd >= 0 && cmd <= 1000) {
				atomic_set(&command, cmd);
				MARK(2, job.id);
				ps_job_answer(job.id, PS_OK, cmd, PS_OTHER, 0, NULL);
			} else {
				MARK(2, job.id);
				ps_job_answer(job.id, PS_REJECT, 0, PS_OTHER, 0, NULL);
			}
		}
		printk("SMOKE words id=%u neigh=%08x far=%08x below=%08x\n", job.id, ps_neighbour[0],
		       ps_far, *(volatile uint32_t *)(((uintptr_t)ps_plugin_stack - 4)));
	}
}
#endif
