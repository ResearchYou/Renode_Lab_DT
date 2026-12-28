/* One thread sleeps until a reading is due or a request is complete. Bytes that are not ours
 * switch the receiver off until the line has been quiet for a millisecond. */
#include <zephyr/kernel.h>

#include "meter.h"

#define RX_QUIET_TICKS 2

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static K_SEM_DEFINE(grid_due, 0, 1);
static atomic_t pulses;
static int16_t temperature;
static uint8_t rx[METER_REQ_LEN];
static size_t rx_len;

static void on_pulse(void)
{
	atomic_add(&pulses, meter_pulses_take());
}

static void on_quiet(struct k_timer *t)
{
	rx_len = 0;
	meter_rx_enable();
}
static K_TIMER_DEFINE(quiet_timer, on_quiet, NULL);

static void on_byte(uint8_t b)
{
	if (rx_len == 0 && b != METER_REQ_SOF) {
		meter_rx_disable();
		k_timer_start(&quiet_timer, K_TICKS(RX_QUIET_TICKS), K_NO_WAIT);
		return;
	}
	rx[rx_len++] = b;
	if (rx_len == METER_REQ_LEN) {
		if (meter_crc8(rx, 6) == rx[6]) {
			k_msgq_put(&frames, rx, K_NO_WAIT);
		}
		rx_len = 0;
	}
	k_timer_start(&quiet_timer, K_TICKS(RX_QUIET_TICKS), K_NO_WAIT);
}

static void on_grid(struct k_timer *t)
{
	k_sem_give(&grid_due);
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);

static void answer(const uint8_t *frame, struct meter_grid *grid)
{
	struct meter_request rq;
	uint8_t out[METER_ANS_LEN];

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid->origin), K_NO_WAIT);
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

void app_run(void)
{
	uint8_t frame[METER_REQ_LEN];
	struct meter_grid grid = { .period = meter_period_ticks() };
	struct k_poll_event ev[2] = {
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &grid_due),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &frames),
	};

	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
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
			answer(frame, &grid);
		}
	}
}
