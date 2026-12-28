/* Accepted (SPEC-DELTA qt02 item 3) with the deferred answer: the grid timer is restarted with a
 * relative period from the woken thread (the kernel takes the added tick off, so the grid holds);
 * a second timer holds the earliest deferred due. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static K_SEM_DEFINE(grid_due, 0, 1);
static K_SEM_DEFINE(defer_due, 0, 1);
static atomic_t pulses;
static int16_t temperature;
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
	}
}

static void on_grid(struct k_timer *t)
{
	k_sem_give(&grid_due);
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);

static void on_defer(struct k_timer *t)
{
	k_sem_give(&defer_due);
}
static K_TIMER_DEFINE(defer_timer, on_defer, NULL);

static void arm_defer(void)
{
	if (pending_n > 0) {
		k_timer_start(&defer_timer, K_TIMEOUT_ABS_TICKS(pending[0].due), K_NO_WAIT);
	}
}

static void send_answer(const struct meter_request *rq)
{
	uint8_t out[METER_ANS_LEN];

	meter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

static void answer(const uint8_t *frame, struct meter_grid *grid)
{
	struct meter_request rq;

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid->origin), K_NO_WAIT);
		send_answer(&rq);
	} else if (rq.cmd == METER_CMD_DEFER) {
		int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;

		pending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX,
					       rq.nonce, due);
		arm_defer();
	} else {
		send_answer(&rq);
	}
}

void app_run(void)
{
	uint8_t frame[METER_REQ_LEN];
	struct meter_grid grid = { .period = meter_period_ticks() };
	struct k_poll_event ev[3] = {
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &grid_due),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &defer_due),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &frames),
	};

	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
	for (;;) {
		k_poll(ev, 3, K_FOREVER);
		for (int i = 0; i < 3; i++) {
			ev[i].state = K_POLL_STATE_NOT_READY;
		}
		if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
			temperature = meter_temp_read();
			k_timer_start(&grid_timer,
				      K_TICKS(grid.period),
				      K_NO_WAIT);
		}
		if (k_sem_take(&defer_due, K_NO_WAIT) == 0) {
			int64_t now = k_uptime_ticks();
			uint16_t nonce;

			while (meter_defer_take(pending, &pending_n, now, &nonce)) {
				struct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0,
							    .nonce = nonce };

				send_answer(&rq);
			}
			arm_defer();
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame, &grid);
		}
	}
}
