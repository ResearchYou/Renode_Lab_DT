/*
 * The fatal error handler, the boot path and the acknowledgement: a solution of level 1.
 * Level 2 is yours to add (problem.md).
 */
#include <zephyr/kernel.h>
#include <zephyr/fatal.h>
#include "watch.h"

static uint32_t ring[SW_SLOTS][SW_REC_WORDS];

static void ring_load(void)
{
	for (int i = 0; i < SW_SLOTS * SW_REC_WORDS; i++) {
		ring[i / SW_REC_WORDS][i % SW_REC_WORDS] = sw_store_read(i);
	}
}

/* The newest record of the ring as loaded, NULL if there is none. */
static const uint32_t *newest(void)
{
	int n = sw_newest((const uint32_t (*)[SW_REC_WORDS])ring);

	return n < 0 ? NULL : ring[n];
}

static void record_and_halt(const struct sw_fault *f)
{
	uint32_t rec[SW_REC_WORDS];
	const uint32_t *last;
	int slot;

	ring_load();
	last = newest();
	slot = sw_next_slot((const uint32_t (*)[SW_REC_WORDS])ring);
	sw_record_build(rec, last ? last[1] + 1 : 1, f);
	for (int i = 0; i < SW_REC_WORDS; i++) {
		sw_store_write(slot * SW_REC_WORDS + i, rec[i]);
	}
	for (;;) {
		k_cpu_idle();
	}
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
	struct sw_fault f = {0};

	/* the safe state first: the record takes milliseconds */
	sw_pump_set(false);
	(void)irq_lock();

	f.kind = SW_KIND_ILLEGAL;
	if (reason == K_ERR_KERNEL_PANIC) {
		f.kind = SW_KIND_PANIC;
		f.code = sw_panic_code();
	}
	f.pc = esf->basic.pc;
	f.lr = esf->basic.lr;
	f.context = (esf->basic.xpsr & 0x1ff) != 0;
	f.job = f.context ? 0 : sw_job_current();
	record_and_halt(&f);
}

static void on_ack(void)
{
	const uint32_t *last;

	ring_load();
	last = newest();
	sw_store_write(SW_USER_BASE, last ? last[1] : 0);
	sw_pump_set(true);
}

void sw_app_start(void)
{
	uint8_t frame[SW_FRAME_LEN];
	const uint32_t *last;

	ring_load();
	last = newest();
	sw_boot_frame(frame, last);
	sw_report_send(frame, SW_FRAME_LEN);
	sw_on_ack(on_ack);
	if (last == NULL || last[1] <= sw_store_read(SW_USER_BASE)) {
		sw_pump_set(true);
	}
}

/* Called by a worker before and after every job it runs; job is the job's id. */
void sw_job_begin(uint32_t job)
{
	ARG_UNUSED(job);
}

void sw_job_end(uint32_t job)
{
	ARG_UNUSED(job);
}
