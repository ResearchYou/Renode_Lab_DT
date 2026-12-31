/* The wall around the plugin: two scratch partitions, a user thread per job, and a supervisor
 * that waits for the thread's end rather than its semaphore.
 */
#include <zephyr/kernel.h>
#include <zephyr/app_memory/mem_domain.h>
#include <zephyr/sys/libc-hooks.h>
#include <string.h>
#include "ps.h"

#define PLUGIN_PRIO 5
#define DEADLINE_MS 100
#define BACKOFF_MS 40

static struct {
	atomic_t command;
	struct ps_fault fault;
	bool faulted;
	struct ps_health health;
	bool quarantined;
} own = {.command = ATOMIC_INIT(500)};

static K_SEM_DEFINE(done, 0, 1);
static struct k_thread plugin;
static struct k_mem_domain domain;

int32_t ps_command(void)
{
	return (int32_t)atomic_get(&own.command);
}

void ps_on_fault(const struct ps_fault *f)
{
	own.fault = *f;
	own.faulted = true;
}

static void wall_init(void)
{
	static struct k_mem_partition parts[2] = {
		{.attr = K_MEM_PARTITION_P_RW_U_RW},
		{.attr = K_MEM_PARTITION_P_RW_U_RW},
	};
	struct k_mem_partition *all[] = {&z_libc_partition, &parts[0], &parts[1]};
	struct ps_region grants[2] = {
		{(uintptr_t)ps_scratch, 128},
		{(uintptr_t)ps_scratch + 128, 128},
	};
	struct ps_region keep = {(uintptr_t)&own, sizeof(own)};

	if (!ps_layout_ok(grants, 2, &keep, 1)) {
		k_panic();
	}
	for (int i = 0; i < 2; i++) {
		parts[i].start = grants[i].base;
		parts[i].size = grants[i].size;
	}
	if (k_mem_domain_init(&domain, ARRAY_SIZE(all), all) != 0) {
		k_panic();
	}
}

static void plugin_entry(void *box, void *unused1, void *unused2)
{
	ARG_UNUSED(unused1);
	ARG_UNUSED(unused2);
	ps_plugin_run(box);
}

static void plugin_start(struct ps_box *box)
{
	k_thread_create(&plugin, ps_plugin_stack, K_THREAD_STACK_SIZEOF(ps_plugin_stack),
			plugin_entry, box, NULL, NULL, PLUGIN_PRIO, K_USER, K_FOREVER);
	if (k_mem_domain_add_thread(&domain, &plugin) != 0) {
		k_panic();
	}
	k_object_access_grant(&done, &plugin);
	k_thread_start(&plugin);
}

static void fault_or_timeout(void)
{
	/* the plugin's table in scratch may be left half refreshed: clear it */
	memset(ps_scratch + 128, 0, PS_SCRATCH_LEN - 128);
	uint32_t wait_ms = ps_after_fault(&own.health, k_uptime_get_32());

	if (wait_ms == PS_QUARANTINE) {
		own.quarantined = true;
		wait_ms = BACKOFF_MS;
	}
	if (wait_ms != 0) {
		k_msleep(wait_ms);
	}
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
		if (job.release) {
			ps_release(&own.health);
			own.quarantined = false;
		} else if (own.quarantined) {
			ps_job_answer(job.id, PS_QUAR, 0, PS_OTHER, 0, NULL);
			continue;
		}
		box->orders = job.orders;
		box->cmd = -1;
		box->done = &done;
		own.faulted = false;
		k_sem_reset(&done);
		plugin_start(box);

		int ret = k_thread_join(&plugin, K_MSEC(DEADLINE_MS));
		bool timed_out = (ret == -EAGAIN);

		if (timed_out) {
			k_thread_abort(&plugin);
		}
		int32_t cmd = box->cmd;

		if (own.faulted) {
			ps_job_answer(job.id, PS_FAULT, 0, ps_classify(own.fault.reason),
				      own.fault.address, own.fault.thread);
			fault_or_timeout();
		} else if (timed_out) {
			ps_job_answer(job.id, PS_TIMEOUT, 0, PS_OTHER, 0, &plugin);
			fault_or_timeout();
		} else if (job.release) {
			ps_job_answer(job.id, PS_OK, (int32_t)atomic_get(&own.command),
				      PS_OTHER, 0, NULL);
		} else if (cmd < 0 || cmd > 1000) {
			ps_job_answer(job.id, PS_REJECT, 0, PS_OTHER, 0, NULL);
		} else {
			atomic_set(&own.command, cmd);
			ps_job_answer(job.id, PS_OK, cmd, PS_OTHER, 0, NULL);
		}
	}
}
