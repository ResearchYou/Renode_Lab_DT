/* Accepted (SPEC section 6, workqueue_and_msgq): everything is work on the system queue; a pulse is two
 * work items and two reads of the register. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;

static void grid_fn(struct k_work *w)
{
	temperature = meter_temp_read();
	k_work_reschedule(k_work_delayable_from_work(w),
			  K_TIMEOUT_ABS_TICKS(meter_grid_next(&grid, k_uptime_ticks())));
}
static K_WORK_DELAYABLE_DEFINE(grid_work, grid_fn);

static void again_fn(struct k_work *w)
{
	atomic_add(&pulses, meter_pulses_take());
}
static K_WORK_DEFINE(again_work, again_fn);

static void pulse_fn(struct k_work *w)
{
	atomic_add(&pulses, meter_pulses_take());
	k_work_submit(&again_work); /* anything that came while we read */
}
static K_WORK_DEFINE(pulse_work, pulse_fn);

static void on_pulse(void)
{
	k_work_submit(&pulse_work);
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
		k_work_reschedule(&grid_work, K_TIMEOUT_ABS_TICKS(grid.origin));
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

static void answer_fn(struct k_work *w)
{
	uint8_t frame[METER_REQ_LEN];

	while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
		answer(frame);
	}
}
static K_WORK_DEFINE(answer_work, answer_fn);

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
		k_work_submit(&answer_work);
	}
}

void app_run(void)
{
	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	k_work_reschedule(&grid_work, K_TIMEOUT_ABS_TICKS(grid.origin));
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
