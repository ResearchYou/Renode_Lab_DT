/* Accepted (SPEC section 6, thread_per_source): a thread for each wake source; the grid thread sleeps
 * to the absolute instant, the pulse register is read in a thread. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static K_SEM_DEFINE(pulsed, 0, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;

static void on_pulse(void)
{
	k_sem_give(&pulsed);
}

static void on_byte(uint8_t b)
{
	static uint8_t rx[METER_REQ_LEN];
	static size_t len;

	if (len == 0 && b != METER_REQ_SOF) {
		return;
	}
	rx[len++] = b;
	if (len == METER_REQ_LEN) {
		len = 0;
		k_msgq_put(&frames, rx, K_NO_WAIT);
	}
}

static void answer(const uint8_t *frame)
{
	struct meter_request rq;
	uint8_t out[METER_ANS_LEN];

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		/* the grid thread already sleeps to the new origin */
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

static void pulse_thread(void *a, void *b, void *c)
{
	for (;;) {
		k_sem_take(&pulsed, K_FOREVER);
		atomic_add(&pulses, meter_pulses_take());
	}
}
K_THREAD_DEFINE(pulser, 768, pulse_thread, NULL, NULL, NULL, -2, 0, 0);

static void link_thread(void *a, void *b, void *c)
{
	uint8_t frame[METER_REQ_LEN];

	for (;;) {
		k_msgq_get(&frames, frame, K_FOREVER);
		answer(frame);
	}
}
K_THREAD_DEFINE(linker, 1024, link_thread, NULL, NULL, NULL, -1, 0, 0);

void app_run(void)
{
	int64_t next;

	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	next = grid.origin;
	for (;;) {
		k_sleep(K_TIMEOUT_ABS_TICKS(next));
		temperature = meter_temp_read();
		next = meter_grid_next(&grid, k_uptime_ticks());
	}
}
