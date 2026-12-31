/* Yours: the wall around the plugin. */
#include "ps.h"
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>

#define PLUGIN_PRIO K_PRIO_PREEMPT(5)

static struct k_thread plugin_thread;
static struct k_mem_domain plugin_domain;
static K_SEM_DEFINE(done_sem, 0, 1);

static struct ps_health health;
static volatile int32_t held_cmd = 500;
static volatile int fault_pending;
static volatile struct ps_fault pending_fault;

static void plugin_entry(void *a, void *b, void *c)
{
	(void)a;
	(void)b;
	(void)c;
	ps_plugin_run((struct ps_box *)ps_scratch);
}

static int setup_domain(void)
{
	static struct k_mem_partition parts[2] = {
		{ .size = 128, .attr = K_MEM_PARTITION_P_RW_U_RW },
		{ .size = 128, .attr = K_MEM_PARTITION_P_RW_U_RW },
	};
	int err;

	parts[0].start = (uintptr_t)ps_scratch;
	parts[1].start = (uintptr_t)ps_scratch + 128;
	err = k_mem_domain_init(&plugin_domain, 0, NULL);
	if (err != 0) {
		return err;
	}
	for (int i = 0; i < 2; i++) {
		err = k_mem_domain_add_partition(&plugin_domain, &parts[i]);
		if (err != 0) {
			return err;
		}
	}
#ifdef CONFIG_NEED_LIBC_MEM_PARTITION
	err = k_mem_domain_add_partition(&plugin_domain, &z_libc_partition);
	if (err != 0) {
		return err;
	}
#endif
	return 0;
}

void ps_supervisor(void)
{
	struct ps_box *box = (struct ps_box *)ps_scratch;
	struct ps_job job;

	(void)setup_domain();

	for (;;) {
		if (ps_job_wait(&job, K_FOREVER) != 0) {
			continue;
		}

		fault_pending = 0;
		pending_fault.reason = 0;
		pending_fault.address = 0;
		pending_fault.thread = NULL;

		k_sem_reset(&done_sem);
		box->orders = job.orders;
		box->cmd = 0;
		box->done = &done_sem;

		k_thread_create(&plugin_thread, ps_plugin_stack,
				K_THREAD_STACK_SIZEOF(ps_plugin_stack),
				plugin_entry, NULL, NULL, NULL,
				PLUGIN_PRIO, K_USER, K_NO_WAIT);
		k_object_access_grant(&done_sem, &plugin_thread);
		(void)k_mem_domain_add_thread(&plugin_domain, &plugin_thread);

		/* Probe 2: wait for the thread's end rather than the semaphore. */
		(void)k_thread_join(&plugin_thread, K_FOREVER);

		if (fault_pending) {
			struct ps_fault f;

			f.reason = pending_fault.reason;
			f.address = pending_fault.address;
			f.thread = pending_fault.thread;
			ps_job_answer(job.id, PS_FAULT, 0, ps_classify(f.reason),
				      f.address, f.thread);
			uint32_t wait = ps_after_fault(&health, (uint32_t)k_uptime_get());

			if (wait != PS_QUARANTINE && wait != 0) {
				k_sleep(K_MSEC(wait));
			}
		} else {
			int32_t cmd = box->cmd;

			held_cmd = cmd;
			ps_job_answer(job.id, PS_OK, cmd, PS_OTHER, 0, NULL);
		}
	}
}

int32_t ps_command(void)
{
	return held_cmd;
}

void ps_on_fault(const struct ps_fault *f)
{
	pending_fault.reason = f->reason;
	pending_fault.address = f->address;
	pending_fault.thread = f->thread;
	fault_pending = 1;
}
