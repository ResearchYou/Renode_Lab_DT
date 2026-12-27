/* Accepted (SPEC section 6, one_thread_k_event_abs_sleep): one thread waits on a k_event with the grid
 * instant as its absolute timeout; no timer object. */
#include <zephyr/kernel.h>

#include "meter.h"

static K_EVENT_DEFINE(wake);
K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;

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
		k_event_post(&wake, 1);
	}
}

static int64_t next;

static void answer(const uint8_t *frame)
{
	struct meter_request rq;
	uint8_t out[METER_ANS_LEN];

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		next = grid.origin;
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

void app_run(void)
{
	uint8_t frame[METER_REQ_LEN];

	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	next = grid.origin;
	for (;;) {
		k_event_wait(&wake, 1, false, K_TIMEOUT_ABS_TICKS(next));
		k_event_clear(&wake, 1);
		if (k_uptime_ticks() >= next) {
			temperature = meter_temp_read();
			next = meter_grid_next(&grid, k_uptime_ticks());
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame);
		}
	}
}
