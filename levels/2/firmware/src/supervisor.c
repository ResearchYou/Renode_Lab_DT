/* The wall around the plugin: a memory domain that grants it the scratch data and libc's own
 * page, a user thread per job, and a supervisor that answers every job.
 */
#include <zephyr/kernel.h>
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>
#include "ps.h"

/* below the supervisor and the control loop, so that both can always take the processor back */
#define PLUGIN_PRIO 5

/* What only the supervisor and the control loop may touch. */
static struct {
	atomic_t command; /* the last good one */
	struct ps_fault fault;
	bool faulted;
	struct ps_health health;
	/* TODO(level 2): whether the plugin is quarantined */
} own = {.command = ATOMIC_INIT(500)};

/* given by the plugin when it has a result, or by the fault handler when it has died */
static K_SEM_DEFINE(done, 0, 1);
static struct k_thread plugin;
static struct k_mem_domain domain;

int32_t ps_command(void)
{
	return (int32_t)atomic_get(&own.command);
}

void ps_on_fault(const struct ps_fault *f)
{
	/* only note it and wake the supervisor: the control loop waits while we are in here */
	own.fault = *f;
	own.faulted = true;
	k_sem_give(&done);
}

static void wall_init(void)
{
	static struct k_mem_partition scratch = {.attr = K_MEM_PARTITION_P_RW_U_RW};
	/* without libc's partition a user thread faults before its first instruction */
	struct k_mem_partition *parts[] = {&z_libc_partition, &scratch};
	struct ps_region grant = {(uintptr_t)ps_scratch, ps_region_size(PS_SCRATCH_LEN)};
	struct ps_region keep = {(uintptr_t)&own, sizeof(own)};

	/* a wall with a hole in it is worse than no plugin at all */
	if (!ps_layout_ok(&grant, 1, &keep, 1)) {
		k_panic();
	}
	scratch.start = grant.base;
	scratch.size = grant.size;
	if (k_mem_domain_init(&domain, ARRAY_SIZE(parts), parts) != 0) {
		k_panic();
	}
}

static void plugin_entry(void *box, void *unused1, void *unused2)
{
	ARG_UNUSED(unused1);
	ARG_UNUSED(unused2);
	ps_plugin_run(box);
}

/* A new thread for every job: nothing of the job before is left in it. */
static void plugin_start(struct ps_box *box)
{
	k_thread_create(&plugin, ps_plugin_stack, K_THREAD_STACK_SIZEOF(ps_plugin_stack),
			plugin_entry, box, NULL, NULL, PLUGIN_PRIO, K_USER, K_FOREVER);
	if (k_mem_domain_add_thread(&domain, &plugin) != 0) {
		k_panic();
	}
	k_thread_access_grant(&plugin, &done);
	k_thread_start(&plugin);
}

void ps_supervisor(void)
{
	struct ps_box *box = (struct ps_box *)ps_scratch;

	wall_init();
	for (;;) {
		struct ps_job job;

		if (ps_job_wait(&job, K_FOREVER) != 0) {
			continue;
		}
		/* TODO(level 2): the release job, and what a quarantined plugin's jobs get */
		box->orders = job.orders;
		box->cmd = -1;
		box->done = &done;
		own.faulted = false;
		k_sem_reset(&done);
		plugin_start(box);
		/* TODO(level 2): a plugin that does not finish must be stopped and answered */
		k_sem_take(&done, K_FOREVER);
		/* stop it first: after this nothing can change the box or signal again */
		k_thread_abort(&plugin);
		/* read once: what is checked is what the control loop gets */
		int32_t cmd = box->cmd;

		if (own.faulted) {
			uint32_t wait_ms = ps_after_fault(&own.health, k_uptime_get_32());

			ps_job_answer(job.id, PS_FAULT, 0, ps_classify(own.fault.reason),
				      own.fault.address, own.fault.thread);
			k_msleep(wait_ms);
		} else {
			/* TODO(level 2): a result out of range */
			atomic_set(&own.command, cmd);
			ps_job_answer(job.id, PS_OK, cmd, PS_OTHER, 0, NULL);
		}
	}
}
