/* One thread sleeps until whichever periodic job is due first. One timer serves both grids. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static K_SEM_DEFINE(grid_due, 0, 1);
static atomic_t pulses;
static int16_t temperature;
static uint16_t log_seq;
static struct meter_grid grid;
static struct meter_grid lgrid;
static int64_t next_temp;
static int64_t next_log;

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

static void arm_timer(void)
{
	int64_t at = next_temp < next_log ? next_temp : next_log;

	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(at), K_NO_WAIT);
}

static void write_log(void)
{
	uint8_t rec[METER_LOG_LEN];

	meter_build_log(rec, (uint32_t)atomic_get(&pulses), temperature, log_seq++);
	meter_log_send(rec, sizeof(rec));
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
		next_temp = grid.origin;
		arm_timer();
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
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

	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.period = meter_period_ticks();
	lgrid.period = meter_log_period_ticks();
	next_temp = next_log = meter_start();
	grid.origin = lgrid.origin = next_temp;
	arm_timer();
	for (;;) {
		k_poll(ev, 2, K_FOREVER);
		ev[0].state = K_POLL_STATE_NOT_READY;
		ev[1].state = K_POLL_STATE_NOT_READY;
		if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
			int64_t now = k_uptime_ticks();

			if (now >= next_temp) {
				temperature = meter_temp_read();
				next_temp = meter_grid_next(&grid, now);
			}
			if (now >= next_log) {
				write_log();
				next_log = meter_grid_next(&lgrid, now);
			}
			arm_timer();
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame);
		}
	}
}
