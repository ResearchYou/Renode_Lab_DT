/* Accepted (SPEC section 6, one_thread_k_event_abs_sleep) with the deferred answer: one thread
 * waits on a k_event with the earliest of the grid instant and the earliest due instant as its
 * absolute timeout; no timer object. */
#include <zephyr/kernel.h>

#include "meter.h"

static K_EVENT_DEFINE(wake);
K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;
static struct meter_defer pending[METER_DEFER_MAX];
static int pending_n;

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

static void send_answer(const struct meter_request *rq)
{
	uint8_t out[METER_ANS_LEN];

	meter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

static void answer(const uint8_t *frame)
{
	struct meter_request rq;

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		next = grid.origin;
		send_answer(&rq);
	} else if (rq.cmd == METER_CMD_DEFER) {
		int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;

		pending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX, rq.nonce, due);
	} else {
		send_answer(&rq);
	}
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
		int64_t at = next;

		if (pending_n > 0 && pending[0].due < at) {
			at = pending[0].due;
		}
		k_event_wait(&wake, 1, false, K_TIMEOUT_ABS_TICKS(at));
		k_event_clear(&wake, 1);
		int64_t now = k_uptime_ticks();

		if (now >= next) {
			temperature = meter_temp_read();
			next = meter_grid_next(&grid, now);
		}
		uint16_t nonce;

		while (meter_defer_take(pending, &pending_n, now, &nonce)) {
			struct meter_request rq = {
				.cmd = METER_CMD_DEFER,
				.arg = 0,
				.nonce = nonce,
			};

			send_answer(&rq);
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame);
		}
	}
}
