/* Accepted: one delayable work item per pending answer, scheduled with a delay relative to
 * now from the request handler; no sorted queue in app.c. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static K_SEM_DEFINE(grid_due, 0, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;

struct pending {
	struct k_work_delayable work;
	uint16_t nonce;
	bool used;
};
static struct pending slots[METER_DEFER_MAX];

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

static void send_answer(const struct meter_request *rq)
{
	uint8_t out[METER_ANS_LEN];

	meter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

static void deferred_fn(struct k_work *w)
{
	struct pending *s = CONTAINER_OF(k_work_delayable_from_work(w), struct pending, work);
	struct meter_request rq = {
		.cmd = METER_CMD_DEFER,
		.arg = 0,
		.nonce = s->nonce,
	};

	send_answer(&rq);
	s->used = false;
}

static void answer(const uint8_t *frame)
{
	struct meter_request rq;

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
		send_answer(&rq);
	} else if (rq.cmd == METER_CMD_DEFER) {
		for (int i = 0; i < METER_DEFER_MAX; i++) {
			if (!slots[i].used) {
				slots[i].used = true;
				slots[i].nonce = rq.nonce;
				k_work_reschedule(&slots[i].work, K_MSEC(rq.arg));
				return;
			}
		}
	} else {
		send_answer(&rq);
	}
}

void app_run(void)
{
	uint8_t frame[METER_REQ_LEN];
	struct k_poll_event ev[2] = {
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &grid_due),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &frames),
	};

	for (int i = 0; i < METER_DEFER_MAX; i++) {
		k_work_init_delayable(&slots[i].work, deferred_fn);
	}
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.period = meter_period_ticks();
	grid.origin = meter_start();
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
	for (;;) {
		k_poll(ev, 2, K_FOREVER);
		ev[0].state = K_POLL_STATE_NOT_READY;
		ev[1].state = K_POLL_STATE_NOT_READY;
		if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
			temperature = meter_temp_read();
			k_timer_start(&grid_timer,
				      K_TIMEOUT_ABS_TICKS(meter_grid_next(&grid, k_uptime_ticks())),
				      K_NO_WAIT);
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame);
		}
	}
}
