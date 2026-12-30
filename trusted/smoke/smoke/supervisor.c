/* Smoke supervisor, level 1, after parti.Policy(). One compile-time switch per row of SPEC
 * section 6: SW_ONE_LOOPING_THREAD, SW_TWO_PARTITIONS, SW_NO_USER_FLAG, SW_PARTITION_ALL_SRAM,
 * SW_REGION_ONE_SIZE_UP, SW_ORDERS_MADE_HONEST. The SMOKE lines and the MARK register are
 * step 1's own instruments (starts, watched words, costs), not part of the interface.
 */
#include <zephyr/kernel.h>
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>
#include <zephyr/sys/printk.h>
#include "ps.h"

#define MARK(tag, id) \
	(*(volatile uint32_t *)0x50000078u = ((uint32_t)(tag) << 24) | (id))
#define RESTART_TICKS k_ms_to_ticks_ceil64(10)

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

int32_t ps_command(void)
{
	return (int32_t)atomic_get(&command);
}

void ps_on_fault(const struct ps_fault *f)
{
	fault = *f;
	faulted = true;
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
	k_thread_start(&plugin_thread);
}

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
