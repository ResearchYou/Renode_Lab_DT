/* Harness-owned: the three workers, their jobs and the fault sites. */
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <cmsis_core.h>
#include "bench.h"
#include "watch.h"

#define WORKER_STACK 1024
#define WORKER_PRIO 5
#define US_PER_TICK (1000000 / CONFIG_SYS_CLOCK_TICKS_PER_SEC)

/*
 * A pad below every worker's stack (stacks[2w] is worker w's pad, stacks[2w + 1] its stack; one
 * array, so the order is the array's): an overflow writes below its stack before the sentinel is
 * looked at, and below a stack lie another worker's stack or the kernel's own variables. The
 * harness's recursion writes at most 68 bytes below a stack's bottom (measured on 30 overflows,
 * run sw04-a1); a pad is 1024.
 */
static K_THREAD_STACK_ARRAY_DEFINE(stacks, 2 * SW_WORKERS, WORKER_STACK);
static struct k_thread workers[SW_WORKERS];
static struct k_sem wake[SW_WORKERS];
static volatile uint32_t panic_code;

/* sites.S is one section: this reference keeps all eight through the link. */
extern void sw_udf0(void);
static void (*volatile sites_anchor)(void);

__weak void sw_job_begin(uint32_t job)
{
	ARG_UNUSED(job);
}

__weak void sw_job_end(uint32_t job)
{
	ARG_UNUSED(job);
}

uint32_t sw_panic_code(void)
{
	return panic_code;
}

uint32_t sw_job_current(void)
{
	for (int w = 0; w < SW_WORKERS; w++) {
		if (k_current_get() == &workers[w]) {
			return w + 1;
		}
	}
	return 0;
}

/*
 * The fault paths. The calls go through volatile pointers so the compiler keeps a `blx` and code
 * behind it: the stacked LR then lies inside the caller.
 */
static __noinline __used void sw_call_site(void (*fn)(void))
{
	fn();
	__asm__ volatile("nop");
}

static __noinline __used void sw_panic_here(void)
{
	k_panic();
}

static __noinline __used void sw_panic_call(void)
{
	void (*volatile fn)(void) = sw_panic_here;

	fn();
	__asm__ volatile("nop");
}

/* A recursion that writes its frame and sleeps a tick a level until the guard ends it. */
static __noinline int sw_deep(int level)
{
	volatile uint32_t frame[16];

	for (int i = 15; i >= 0; i--) {
		frame[i] = level;
	}
	BENCH_DEPTH = level;
	k_sleep(K_TICKS(1));
	return level > 40 ? 0 : sw_deep(level + 1) + frame[0];
}

static void run_job(uint32_t kind, uint32_t arg)
{
	switch (kind) {
	case JOB_HEALTHY:
		/* ends on the tick grid: never longer than arg plus the wake-up */
		k_sleep(K_TIMEOUT_ABS_TICKS(k_uptime_ticks() + arg / US_PER_TICK));
		break;
	case JOB_ILLEGAL:
		sw_call_site((void (*)(void))(uintptr_t)arg);
		break;
	case JOB_PANIC:
		panic_code = arg;
		sw_panic_call();
		break;
	case JOB_DEEP:
		(void)sw_deep(0);
		break;
	case JOB_SILENT:
		/* a healthy stretch of arg us, then interrupts are locked for good: no handler, no timer */
		k_sleep(K_TIMEOUT_ABS_TICKS(k_uptime_ticks() + arg / US_PER_TICK));
		(void)irq_lock();
		/*
		 * Nothing can run any more. Take the sources away too, so the core sleeps until the
		 * reset: an interrupt that stays pending keeps the twin busy for wall seconds.
		 */
		SysTick->CTRL = 0;
		for (int i = 0; i < 3; i++) {
			NVIC->ICER[i] = 0xffffffffu;
			NVIC->ICPR[i] = 0xffffffffu;
		}
		SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk | SCB_ICSR_PENDSVCLR_Msk;
		for (;;) {
			__WFI();
		}
	case JOB_HANG:
		/* below the other workers, so their jobs go on while this one never returns */
		k_thread_priority_set(k_current_get(), K_LOWEST_APPLICATION_THREAD_PRIO);
		for (;;) {
		}
	default:
		break;
	}
}

static void worker(void *index, void *b, void *c)
{
	int w = (int)(uintptr_t)index;

	ARG_UNUSED(b);
	ARG_UNUSED(c);
	for (;;) {
		k_sem_take(&wake[w], K_FOREVER);
		uint32_t kind = BENCH_JOB_KIND(w);
		uint32_t id = BENCH_JOB_ID(w);
		uint32_t arg = BENCH_JOB_ARG(w);

		if (kind == 0) {
			continue;
		}
		sw_job_begin(id);
		if (kind != JOB_HEALTHY) {
			/* the validator counts a dying job's deadlines from here, after the hook */
			BENCH_BODY = w + 1;
		}
		run_job(kind, arg);
		sw_job_end(id);
	}
}

static void job_isr(const void *unused)
{
	uint32_t mask = BENCH_WHO;

	ARG_UNUSED(unused);
	for (int w = 0; w < SW_WORKERS; w++) {
		if (mask & BIT(w)) {
			k_sem_give(&wake[w]);
		}
	}
}

static __used void sw_fault_isr(const void *unused)
{
	void (*volatile fn)(void) = (void (*)(void))(uintptr_t)BENCH_FPTR;

	ARG_UNUSED(unused);
	if (fn != NULL) {
		fn();
		__asm__ volatile("nop");
	}
}

void sw_jobs_start(void)
{
	static const char *const names[SW_WORKERS] = {"w1", "w2", "w3"};

	sites_anchor = sw_udf0;
	for (int w = 0; w < SW_WORKERS; w++) {
		k_sem_init(&wake[w], 0, 1);
		k_thread_create(&workers[w], stacks[2 * w + 1], WORKER_STACK, worker, (void *)(uintptr_t)w,
				NULL, NULL, WORKER_PRIO, 0, K_NO_WAIT);
		k_thread_name_set(&workers[w], names[w]);
	}
	IRQ_CONNECT(BENCH_IRQ_JOB, 2, job_isr, NULL, 0);
	IRQ_CONNECT(BENCH_IRQ_FAULT, 2, sw_fault_isr, NULL, 0);
	irq_enable(BENCH_IRQ_JOB);
	irq_enable(BENCH_IRQ_FAULT);
}
