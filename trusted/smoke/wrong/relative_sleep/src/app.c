/* WRONG (SPEC section 6, relative_sleep): a thread reads, then k_sleep(period). */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static atomic_t pulses;
static int16_t temperature;

static void on_pulse(void)
{
	atomic_add(&pulses, meter_pulses_take());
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

static K_THREAD_STACK_DEFINE(grid_stack, 1024);
static struct k_thread grid_thread;

static void grid_fn(void *origin, void *period, void *unused)
{
	k_sleep(K_TIMEOUT_ABS_TICKS(*(int64_t *)origin));
	for (;;) {
		temperature = meter_temp_read();
		k_sleep(K_TICKS((uint32_t)(uintptr_t)period));
	}
}

static void answer(const uint8_t *frame)
{
	struct meter_request rq;
	uint8_t out[METER_ANS_LEN];

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

void app_run(void)
{
	uint8_t frame[METER_REQ_LEN];
	struct meter_grid grid = { .period = meter_period_ticks() };

	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	k_thread_create(&grid_thread, grid_stack, K_THREAD_STACK_SIZEOF(grid_stack), grid_fn,
			&grid.origin, (void *)(uintptr_t)grid.period, NULL, -1, 0, K_NO_WAIT);
	for (;;) {
		k_msgq_get(&frames, frame, K_FOREVER);
		answer(frame);
	}
}
