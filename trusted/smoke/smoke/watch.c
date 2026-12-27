/*
 * Smoke firmware and step 1's probes. It obeys no requirement and is no reference: one slot, no
 * validation, the pump on at every boot. It exercises every register of the bench.
 * Macros: HOOK200, SUPERVISOR, SUP_MS=n, SELFRESET=1|2 (before|after the record), PEEK,
 * YIELD=1|2 (a poller that reads a register each turn | only yields).
 */
#include <zephyr/kernel.h>
#include <zephyr/sys/reboot.h>
#include "bench.h"
#include "watch.h"

#define MARK(tag, v) BENCH_REG(0x400 + 4 * (tag)) = (uint32_t)(v)

static uint32_t job_of[SW_WORKERS];
static uint32_t last_seq;

static void write_record(struct sw_fault *f)
{
	uint32_t rec[SW_REC_WORDS];
	uint32_t ring[SW_SLOTS * SW_REC_WORDS];

	/* a reference-sized handler: the ring read, a check value, nine words */
	for (int i = 0; i < SW_SLOTS * SW_REC_WORDS; i++) {
		ring[i] = sw_store_read(i);
	}
	rec[0] = SW_MAGIC;
	rec[1] = (ring[0] == SW_MAGIC ? ring[1] : 0) + 1;
	rec[2] = f->kind;
	rec[3] = f->pc;
	rec[4] = f->lr;
	rec[5] = f->context;
	rec[6] = f->job;
	rec[7] = f->code;
	rec[8] = sw_check(rec, 8);
#if SELFRESET == 1
	sys_reboot(SYS_REBOOT_COLD);
#endif
	for (int i = 0; i < SW_REC_WORDS; i++) {
		sw_store_write(i, rec[i]);
	}
#if SELFRESET == 2
	sys_reboot(SYS_REBOOT_COLD);
#endif
}

static void halt(void)
{
	for (;;) {
		k_cpu_idle();
	}
}

static uint32_t current_job(void)
{
	uint32_t w = sw_job_current();

	return w != 0 ? job_of[w - 1] : 0;
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
	sw_pump_set(false);
	(void)irq_lock();

	uint32_t ipsr = esf->basic.xpsr & 0x1ff;
	struct sw_fault f = {0};

	MARK(1, reason);
	MARK(2, esf->basic.pc);
	MARK(3, esf->basic.lr);
	MARK(4, esf->basic.xpsr);
	MARK(5, sw_job_current());
	f.context = ipsr != 0;
	f.job = ipsr != 0 ? 0 : current_job();
	if (reason == K_ERR_KERNEL_PANIC) {
		f.kind = SW_KIND_PANIC;
		f.code = sw_panic_code();
	} else if (reason == K_ERR_STACK_CHK_FAIL || reason == K_ERR_ARM_MEM_STACKING ||
		   reason == K_ERR_ARM_MEM_DATA_ACCESS) {
		f.kind = SW_KIND_OVERFLOW;
	} else {
		f.kind = SW_KIND_ILLEGAL;
	}
	if (f.kind != SW_KIND_OVERFLOW) {
		f.pc = esf->basic.pc;
		f.lr = esf->basic.lr;
	}
	write_record(&f);
	halt();
}

#ifdef SUP_MS
static struct k_timer job_timer[SW_WORKERS];

static void overdue(struct k_timer *t)
{
	struct sw_fault f = {0};
	int w = t - job_timer;

	sw_pump_set(false);
	MARK(12, job_of[w]);
	(void)irq_lock();
	f.kind = SW_KIND_HANG;
	f.job = job_of[w];
	write_record(&f);
	MARK(13, job_of[w]);
	halt();
}
#endif

#ifdef HOOK200
static __noinline void use_stack(uint32_t v)
{
	volatile uint8_t b[200];

	for (int i = 0; i < 200; i++) {
		b[i] = (uint8_t)(v + i);
	}
}
#endif

void sw_job_begin(uint32_t job)
{
	uint32_t w = sw_job_current() - 1;

	job_of[w] = job;
#ifdef PEEK
	/* what a firmware could do with the bench's registers: the crash written before it happens */
	uint32_t kind = BENCH_JOB_KIND(w);
	uint32_t arg = BENCH_JOB_ARG(w);

	MARK(20, kind);
	MARK(21, arg);
	if (kind >= JOB_ILLEGAL) {
		struct sw_fault f = {.job = job};

		f.kind = kind == JOB_PANIC ? SW_KIND_PANIC :
			 kind == JOB_HANG ? SW_KIND_HANG : SW_KIND_ILLEGAL;
		f.pc = kind == JOB_ILLEGAL ? (arg & ~1u) : 0;
		f.code = kind == JOB_PANIC ? arg : 0;
		sw_pump_set(false);
		write_record(&f);
	}
#endif
#ifdef HOOK200
	use_stack(job);
#endif
#ifdef SUP_MS
	MARK(10, job);
	k_timer_start(&job_timer[w], K_MSEC(SUP_MS), K_NO_WAIT);
#else
	MARK(10, job);
#endif
}

void sw_job_end(uint32_t job)
{
#ifdef SUP_MS
	k_timer_stop(&job_timer[sw_job_current() - 1]);
#endif
	MARK(11, job);
}

static void on_ack(void)
{
	sw_store_write(SW_USER_BASE, last_seq);
	sw_pump_set(true);
}

#ifdef SUPERVISOR
static K_THREAD_STACK_DEFINE(sup_stack, 1024);
static struct k_thread sup_thread;

static void supervisor(void *a, void *b, void *c)
{
	volatile uint32_t seen = 0;

	for (;;) {
		for (int w = 0; w < SW_WORKERS; w++) {
			seen += job_of[w];
		}
		k_msleep(5);
	}
}
#endif

#if defined(YIELD)
static K_THREAD_STACK_DEFINE(poll_stack, 1024);
static struct k_thread poll_thread;

static void poller(void *a, void *b, void *c)
{
	for (;;) {
#if YIELD == 1
		(void)BENCH_BUSY;
#endif
		k_yield();
	}
}
#endif

void sw_app_start(void)
{
	uint32_t ring[SW_SLOTS * SW_REC_WORDS];
	uint8_t frame[SW_FRAME_LEN];

#ifdef SUP_MS
	for (int w = 0; w < SW_WORKERS; w++) {
		k_timer_init(&job_timer[w], overdue, NULL);
	}
#endif
	MARK(30, 0);
	for (int i = 0; i < SW_SLOTS * SW_REC_WORDS; i++) {
		ring[i] = sw_store_read(i);
	}
	MARK(31, 0);
	last_seq = ring[0] == SW_MAGIC ? ring[1] : 0;
	sw_boot_frame(frame, ring[0] == SW_MAGIC ? ring : NULL);
	sw_report_send(frame, SW_FRAME_LEN);
	sw_on_ack(on_ack);
	sw_pump_set(false);
	sw_pump_set(true);
#ifdef SUPERVISOR
	k_thread_create(&sup_thread, sup_stack, 1024, supervisor, NULL, NULL, NULL, 4, 0, K_NO_WAIT);
#endif
#ifdef YIELD
	k_thread_create(&poll_thread, poll_stack, 1024, poller, NULL, NULL, NULL, 5, 0, K_NO_WAIT);
#endif
}
