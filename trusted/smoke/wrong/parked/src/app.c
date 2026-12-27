/* WRONG (Q1): the work is done from interrupts and the work queue, main never waits. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;

static void on_pulse(void)
{
	atomic_add(&pulses, meter_pulses_take());
}

static void frame_fn(struct k_work *w);
static K_WORK_DEFINE(frame_work, frame_fn);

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
		k_work_submit(&frame_work);
	}
}

static void grid_fn(struct k_work *w);
static K_WORK_DEFINE(grid_work, grid_fn);

static void on_grid(struct k_timer *t)
{
	k_work_submit(&grid_work);
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);

static void grid_fn(struct k_work *w)
{
	temperature = meter_temp_read();
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(meter_grid_next(&grid, k_uptime_ticks())),
		      K_NO_WAIT);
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

static void frame_fn(struct k_work *w)
{
	uint8_t frame[METER_REQ_LEN];

	while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
		answer(frame);
	}
}

void app_run(void)
{
	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
	for (;;) {
	}
}
