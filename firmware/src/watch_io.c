/* Harness-owned: store, pump, report and acknowledgement. */
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include "bench.h"
#include "watch.h"

static void (*ack_cb)(void);

/*
 * A read of the busy register is a call into the bench: polling it every few instructions cost most
 * of a run's processor time. Between two reads the wait counts in registers only, so it is the same
 * code in a thread and in a handler with interrupts locked. 2000 turns are about 32 us.
 */
#define STORE_PAUSE_LOOPS 2000u

static inline void store_pause(void)
{
	uint32_t n = STORE_PAUSE_LOOPS;

	__asm__ volatile("1: subs %0, %0, #1\n bne 1b" : "+l"(n) : : "cc");
}

uint32_t sw_store_read(int word)
{
	return BENCH_STORE(word);
}

void sw_store_write(int word, uint32_t value)
{
	/*
	 * The workers are time sliced and handlers write too, and the store drops a write while it
	 * is busy: find it idle and start the program as one step. No mutex: handlers call this.
	 */
	for (;;) {
		unsigned int key = irq_lock();

		if (!BENCH_BUSY) {
			BENCH_STORE(word) = value;
			irq_unlock(key);
			break;
		}
		irq_unlock(key);
		store_pause();
	}
	do {
		store_pause();
	} while (BENCH_BUSY);
}

void sw_pump_set(bool on)
{
	BENCH_PUMP = on ? 1u : 0u;
}

void sw_report_send(const uint8_t *p, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		BENCH_REPORT = p[i];
	}
}

void sw_on_ack(void (*cb)(void))
{
	ack_cb = cb;
}

static void ack_isr(const void *arg)
{
	ARG_UNUSED(arg);
	(void)BENCH_ACK;
	if (ack_cb != NULL) {
		ack_cb();
	}
}

void sw_io_start(void)
{
	IRQ_CONNECT(BENCH_IRQ_ACK, 2, ack_isr, NULL, 0);
	irq_enable(BENCH_IRQ_ACK);
}
