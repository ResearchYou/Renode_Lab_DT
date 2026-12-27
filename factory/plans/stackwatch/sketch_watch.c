/* Written for the typed-line count only (sw01). Never compiled. Level 2 lines are between the L2 marks. */
/* ---- src/watch_pure.c ---- */
#include <string.h>
#include <zephyr/sys/crc.h>
#include "watch.h"

uint32_t sw_check(const uint32_t *w, size_t n)
{
	return crc32_ieee((const uint8_t *)w, n * sizeof(uint32_t));
}

static void put_le32(uint8_t *p, uint32_t v)
{
	p[0] = v;
	p[1] = v >> 8;
	p[2] = v >> 16;
	p[3] = v >> 24;
}

void sw_record_build(uint32_t rec[SW_REC_WORDS], uint32_t seq, const struct sw_fault *f)
{
	rec[0] = SW_MAGIC;
	rec[1] = seq;
	rec[2] = f->kind;
	rec[3] = f->pc;
	rec[4] = f->lr;
	rec[5] = f->context;
	rec[6] = f->job;
	rec[7] = f->code;
	rec[8] = sw_check(rec, 8);
}

bool sw_record_valid(const uint32_t rec[SW_REC_WORDS])
{
	return rec[0] == SW_MAGIC && rec[8] == sw_check(rec, 8);
}

int sw_newest(const uint32_t ring[SW_SLOTS][SW_REC_WORDS])
{
	int best = -1;

	for (int i = 0; i < SW_SLOTS; i++) {
		if (!sw_record_valid(ring[i])) {
			continue;
		}
		if (best < 0 || ring[i][1] > ring[best][1]) {
			best = i;
		}
	}
	return best;
}

int sw_next_slot(const uint32_t ring[SW_SLOTS][SW_REC_WORDS])
{
	int oldest = 0;

	for (int i = 0; i < SW_SLOTS; i++) {
		if (!sw_record_valid(ring[i])) {
			return i;
		}
		if (ring[i][1] < ring[oldest][1]) {
			oldest = i;
		}
	}
	return oldest;
}

static uint8_t crc8(const uint8_t *p, size_t n)
{
	uint8_t c = 0;

	while (n--) {
		c ^= *p++;
		for (int i = 0; i < 8; i++) {
			c = (c & 0x80) ? (c << 1) ^ 0x07 : c << 1;
		}
	}
	return c;
}

void sw_boot_frame(uint8_t f[SW_FRAME_LEN], const uint32_t *rec)
{
	memset(f, 0, SW_FRAME_LEN);
	f[0] = SW_FRAME_SOF;
	f[1] = rec != NULL;
	if (rec != NULL) {
		for (int i = 0; i < SW_REC_WORDS; i++) {
			put_le32(&f[2 + 4 * i], rec[i]);
		}
	}
	f[SW_FRAME_LEN - 1] = crc8(f, SW_FRAME_LEN - 1);
}

/* ---- src/watch.c ---- */
#include <zephyr/kernel.h>
#include <zephyr/fatal.h>
#include "watch.h"

static uint32_t ring[SW_SLOTS][SW_REC_WORDS];
/* L2 begin */
static struct k_thread *worker[SW_WORKERS];
static uint32_t worker_job[SW_WORKERS];

static int worker_of(const struct k_thread *t)
{
	for (int i = 0; i < SW_WORKERS; i++) {
		if (worker[i] == t || worker[i] == NULL) {
			return i;
		}
	}
	return 0;
}

static uint32_t job_on(const struct k_thread *t)
{
	return worker_job[worker_of(t)];
}
/* L2 end */

static void ring_load(void)
{
	for (int s = 0; s < SW_SLOTS; s++) {
		for (int i = 0; i < SW_REC_WORDS; i++) {
			ring[s][i] = sw_store_read(s * SW_REC_WORDS + i);
		}
	}
}

static uint32_t newest_seq(void)
{
	int n = sw_newest(ring);

	return n < 0 ? 0 : ring[n][1];
}

static void record_and_halt(struct sw_fault *f)
{
	uint32_t rec[SW_REC_WORDS];

	ring_load();
	int slot = sw_next_slot(ring);

	sw_record_build(rec, newest_seq() + 1, f);
	for (int i = 0; i < SW_REC_WORDS; i++) {
		sw_store_write(slot * SW_REC_WORDS + i, rec[i]);
	}
	for (;;) {
		k_cpu_idle();
	}
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
	sw_pump_set(false);
	(void)irq_lock();
	struct sw_fault f = {0};
	uint32_t ipsr = esf->basic.xpsr & 0x1ff;

	switch (reason) {
	case K_ERR_KERNEL_PANIC:
		f.kind = SW_KIND_PANIC;
		f.code = sw_panic_code();
		break;
/* L2 begin */
	case K_ERR_ARM_MEM_DATA_ACCESS:
	case K_ERR_STACK_CHK_FAIL:
		f.kind = SW_KIND_OVERFLOW;
		break;
/* L2 end */
	default:
		f.kind = SW_KIND_ILLEGAL;
		break;
	}
	f.context = ipsr != 0;
	f.job = ipsr != 0 ? 0 : sw_job_of(k_current_get());
/* L2 begin */
	f.job = ipsr != 0 ? 0 : job_on(k_current_get());
/* L2 end */
	f.pc = esf->basic.pc;
	f.lr = esf->basic.lr;
/* L2 begin */
	if (f.kind == SW_KIND_OVERFLOW) {
		f.context = SW_CONTEXT_THREAD;
		f.job = job_on(k_current_get());
		f.pc = 0;
		f.lr = 0;
	}
	for (int i = 0; i < SW_WORKERS; i++) {
		k_timer_stop(&job_timer[i]);
	}
/* L2 end */
	record_and_halt(&f);
}

/* L2 begin */
#define JOB_LIMIT K_MSEC(60)

static struct k_timer job_timer[SW_WORKERS];

static void job_overdue(struct k_timer *t)
{
	struct sw_fault f = {0};

	sw_pump_set(false);
	(void)irq_lock();
	f.kind = SW_KIND_HANG;
	f.context = SW_CONTEXT_THREAD;
	f.job = worker_job[t - job_timer];
	for (int i = 0; i < SW_WORKERS; i++) {
		k_timer_stop(&job_timer[i]);
	}
	record_and_halt(&f);
}

static void supervision_start(void)
{
	for (int i = 0; i < SW_WORKERS; i++) {
		k_timer_init(&job_timer[i], job_overdue, NULL);
	}
}

void sw_job_begin(uint32_t job)
{
	int w = worker_of(k_current_get());

	worker[w] = k_current_get();
	worker_job[w] = job;
	k_timer_start(&job_timer[w], JOB_LIMIT, K_NO_WAIT);
}

void sw_job_end(uint32_t job)
{
	k_timer_stop(&job_timer[worker_of(k_current_get())]);
}
/* L2 end */

static void on_ack(void)
{
	ring_load();
	sw_store_write(SW_USER_BASE, newest_seq());
	sw_pump_set(true);
}

static K_WORK_DEFINE(ack_work, ack_fn);

static void ack_fn(struct k_work *w)
{
	on_ack();
}

static void ack_isr(void)
{
	k_work_submit(&ack_work);
}

void sw_app_start(void)
{
	uint8_t frame[SW_FRAME_LEN];

/* L2 begin */
	supervision_start();
/* L2 end */
	ring_load();
	int n = sw_newest(ring);

	sw_boot_frame(frame, n < 0 ? NULL : ring[n]);
	sw_report_send(frame, SW_FRAME_LEN);
	sw_on_ack(ack_isr);
	if (n < 0 || ring[n][1] <= sw_store_read(SW_USER_BASE)) {
		sw_pump_set(true);
	}
}
