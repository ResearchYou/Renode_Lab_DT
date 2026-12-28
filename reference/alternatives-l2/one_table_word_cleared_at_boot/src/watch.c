/* Reference, level 2: the fatal error handler, the boot path, the acknowledgement and the
 * supervision of the jobs. */
#include <zephyr/kernel.h>
#include <zephyr/fatal.h>
#include "watch.h"

#define JOB_LIMIT K_MSEC(60)	/* a healthy job ends within 40 ms, a hung one owes 100 */
/* One word a worker: the newest record's number when its job began, and the job; 0: no job. */
#define MARK (SW_USER_BASE + 6)
#define TABLE MARK		/* one byte a worker: the job in progress */
#define TABLE_SEQ (MARK + 1)	/* the newest record's number at this boot */

static uint32_t ring[SW_SLOTS][SW_REC_WORDS];
static uint32_t job_of[SW_WORKERS];	/* the job each worker was last given */
static struct k_timer job_timer[SW_WORKERS];
static uint32_t table;
static K_MUTEX_DEFINE(table_lock);
static uint32_t seq_now;		/* the newest record's number in this life */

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

static void record(const struct sw_fault *f)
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
}

static void record_and_halt(const struct sw_fault *f)
{
	record(f);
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

	f.context = (esf->basic.xpsr & 0x1ff) != 0;
	f.job = f.context ? 0 : job_of[sw_job_current() - 1];
	if (reason == K_ERR_STACK_CHK_FAIL) {
		f.kind = SW_KIND_OVERFLOW;
	} else {
		f.kind = SW_KIND_ILLEGAL;
		if (reason == K_ERR_KERNEL_PANIC) {
			f.kind = SW_KIND_PANIC;
			f.code = sw_panic_code();
		}
		f.pc = esf->basic.pc;
		f.lr = esf->basic.lr;
	}
	record_and_halt(&f);
}

/* A job's timer ran out: it will not return. Called in the timer interrupt. */
static void job_overdue(struct k_timer *timer)
{
	struct sw_fault f = {0};

	sw_pump_set(false);
	(void)irq_lock();
	f.kind = SW_KIND_HANG;
	f.job = job_of[timer - job_timer];
	record_and_halt(&f);
}

void sw_job_begin(uint32_t job)
{
	uint32_t w = sw_job_current() - 1;

	job_of[w] = job;
	k_mutex_lock(&table_lock, K_FOREVER);
	table |= job << 8 * w;
	sw_store_write(TABLE, table);
	k_mutex_unlock(&table_lock);
	k_timer_start(&job_timer[w], JOB_LIMIT, K_NO_WAIT);
}

void sw_job_end(uint32_t job)
{
	uint32_t w = sw_job_current() - 1;

	k_timer_stop(&job_timer[w]);
	k_mutex_lock(&table_lock, K_FOREVER);
	table &= ~(0xffu << 8 * w);
	sw_store_write(TABLE, table);
	k_mutex_unlock(&table_lock);
}

/* A job that began, did not end and left no newer record died without a trace: name it now. */
static void name_the_silent_death(void)
{
	const uint32_t *last;
	uint32_t seq;

	ring_load();
	last = newest();
	seq = last ? last[1] : 0;
	for (int w = 0; w < SW_WORKERS; w++) {
		uint32_t job = (sw_store_read(TABLE) >> 8 * w) & 0xff;

		if (job != 0 && seq <= sw_store_read(TABLE_SEQ)) {
			struct sw_fault f = {.kind = SW_KIND_SILENT, .job = job};

			record(&f);
			return;
		}
	}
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

	for (int w = 0; w < SW_WORKERS; w++) {
		k_timer_init(&job_timer[w], job_overdue, NULL);
	}
	name_the_silent_death();
	ring_load();
	last = newest();
	seq_now = last ? last[1] : 0;
	sw_store_write(TABLE_SEQ, seq_now);
	sw_store_write(TABLE, 0);
	sw_boot_frame(frame, last);
	sw_report_send(frame, SW_FRAME_LEN);
	sw_on_ack(on_ack);
	if (last == NULL || last[1] <= sw_store_read(SW_USER_BASE)) {
		sw_pump_set(true);
	}
}
