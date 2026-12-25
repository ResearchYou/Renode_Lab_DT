/* A firmware on the host: one thread and one interrupt, with a clock that only the costs below move.
 *
 * twin_run() lets it run until a time or until it touches the codec; host_twin.py answers and calls
 * again. fir_block is linked with --wrap, so that every call takes `fir_us` of the thread or the interrupt
 * that made it. The cost was measured in Renode (docs/MEASUREMENTS.md). */
#include <stdlib.h>
#include <string.h>
#include <ucontext.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "gara_audio.h"
#include "gara_codec.h"

enum { REACHED, STATUS, BUFFERS, RUN, DONE, GAIN };

struct request {
	int kind;
	double now_us;
	const int16_t *rx;
	int16_t *tx;
	uint32_t value; /* half of DONE; the answer to STATUS and GAIN */
};

struct context {
	ucontext_t at;
	char stack[256 * 1024];
	double left_us;             /* work or sleep still to be done before it goes on */
	bool active, asleep;
	struct k_sem *waits;
};

static struct context thread, interrupt, *current;
static ucontext_t scheduler;
static struct request asked;
static double now_us, fir_us, latency_us;
static bool line, enabled, wants;
static void (*handler)(const void *);
static const void *handler_arg;

static void yield(void) { swapcontext(&current->at, &scheduler); }

static void spend(double us)
{
	current->left_us = us;
	yield();
}

static uint32_t ask(int kind)
{
	asked.kind = kind;
	wants = true;
	yield();
	return asked.value;
}

/* --- the kernel ------------------------------------------------------------------------------- */

int k_sem_take(struct k_sem *sem, k_timeout_t timeout)
{
	while (sem->count == 0) {
		if (timeout.us == 0) {
			return -16;
		}
		current->waits = sem;
		yield();
	}
	sem->count--;
	return 0;
}

void k_sem_give(struct k_sem *sem)
{
	sem->count += sem->count < sem->limit;
	if (thread.waits == sem) {
		thread.waits = NULL;
	}
}

int32_t k_sleep(k_timeout_t timeout)
{
	static struct k_sem never;

	if (timeout.us < 0) {
		k_sem_take(&never, timeout);
	}
	current->asleep = true;
	spend((double)timeout.us + 1000.0);
	return 0;
}

void k_busy_wait(uint32_t us) { spend(us); }
int64_t k_uptime_get(void) { return (int64_t)(now_us / 1000.0); }
void printk(const char *fmt, ...) { (void)fmt; }
void twin_connect(unsigned int n, void (*isr)(const void *), const void *arg) { (void)n; handler = isr; handler_arg = arg; }
void irq_enable(unsigned int n) { (void)n; enabled = true; }
unsigned int irq_lock(void) { return 0; }
void irq_unlock(unsigned int key) { (void)key; }

/* --- the codec -------------------------------------------------------------------------------- */

void codec_buffers(const int16_t *rx, int16_t *tx) { asked.rx = rx; asked.tx = tx; ask(BUFFERS); }
void codec_run(void) { ask(RUN); }
uint32_t codec_status(void)
{
	spend(10.0); /* so that a loop that polls the register lets time pass */
	return ask(STATUS);
}
uint16_t codec_gain(void) { return (uint16_t)ask(GAIN); }
void codec_done(unsigned int half) { asked.value = half; ask(DONE); }

void __real_fir_block(struct fir *f, const int16_t *in, int32_t *out);
void __wrap_fir_block(struct fir *f, const int16_t *in, int32_t *out)
{
	int32_t result[GARA_BLOCK];

	spend(fir_us / 2);
	__real_fir_block(f, in, result);
	memcpy(out, result, sizeof(result) / 2);
	spend(fir_us / 2);
	memcpy(out + GARA_BLOCK / 2, result + GARA_BLOCK / 2, sizeof(result) / 2);
}

/* --- the scheduler ---------------------------------------------------------------------------- */

static void thread_main(void)
{
	engine_start();
	while (1) {
		engine_work();
	}
}

static void interrupt_main(void)
{
	while (1) {
		handler(handler_arg);
		interrupt.active = false;
		yield();
	}
}

static void prepare(struct context *c, void (*entry)(void))
{
	getcontext(&c->at);
	c->at.uc_stack.ss_sp = c->stack;
	c->at.uc_stack.ss_size = sizeof(c->stack);
	makecontext(&c->at, entry, 0);
}

void twin_init(double fir, double latency, double boot)
{
	fir_us = fir;
	latency_us = latency;
	prepare(&thread, thread_main);
	prepare(&interrupt, interrupt_main);
	thread.active = true;
	thread.left_us = boot;
}

void twin_line(int level) { line = level; }

int twin_run(double until_us, struct request *out)
{
	while (1) {
		struct context *c = NULL;

		if (line && enabled && !interrupt.active) {
			interrupt.active = true;
			interrupt.left_us = latency_us;
		}
		if (interrupt.active) {
			c = &interrupt;
		} else if (thread.waits == NULL) {
			c = &thread;
		}
		if (c == NULL) {
			now_us = until_us;
			return REACHED;
		}
		if (c->left_us > 0) {
			double step = MIN(c->left_us, until_us - now_us);

			c->left_us -= step;
			if (c == &interrupt && thread.asleep) {
				thread.left_us = MAX(0.0, thread.left_us - step); /* sleep goes on */
			}
			now_us += step;
			if (c->left_us > 0) {
				return REACHED;
			}
		}
		c->asleep = false;
		current = c;
		swapcontext(&scheduler, &c->at);
		if (wants) {
			wants = false;
			asked.now_us = now_us;
			*out = asked;
			return asked.kind;
		}
	}
}

void twin_answer(uint32_t value) { asked.value = value; }
