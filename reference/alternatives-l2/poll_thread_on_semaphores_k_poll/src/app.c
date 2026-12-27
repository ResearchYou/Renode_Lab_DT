/* Accepted (SPEC section 6, poll_thread_on_semaphores_k_poll): one thread on k_poll over three semaphores;
 * it reads the pulse register and the sensor and answers from its own ring of frames. */
#include <zephyr/kernel.h>

#include "meter.h"

#include <string.h>

static K_SEM_DEFINE(pulsed, 0, 1);
static K_SEM_DEFINE(due, 0, 1);
static K_SEM_DEFINE(got, 0, 4);
static uint8_t ring[4][METER_REQ_LEN];
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;

static void on_pulse(void)
{
	k_sem_give(&pulsed);
}

static void on_grid(struct k_timer *t)
{
	k_sem_give(&due);
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);

static void on_byte(uint8_t b)
{
	static uint8_t rx[METER_REQ_LEN];
	static size_t len;
	static unsigned int head;

	if (len == 0 && b != METER_REQ_SOF) {
		return;
	}
	rx[len++] = b;
	if (len == METER_REQ_LEN) {
		len = 0;
		memcpy(ring[head++ % 4], rx, METER_REQ_LEN);
		k_sem_give(&got);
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
		k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
	}
	meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

void app_run(void)
{
	struct k_poll_event ev[3] = {
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &pulsed),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &due),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &got),
	};
	unsigned int tail = 0;

	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
	for (;;) {
		k_poll(ev, 3, K_FOREVER);
		for (int i = 0; i < 3; i++) {
			ev[i].state = K_POLL_STATE_NOT_READY;
		}
		if (k_sem_take(&pulsed, K_NO_WAIT) == 0) {
			atomic_add(&pulses, meter_pulses_take());
		}
		if (k_sem_take(&due, K_NO_WAIT) == 0) {
			temperature = meter_temp_read();
			k_timer_start(&grid_timer,
				      K_TIMEOUT_ABS_TICKS(meter_grid_next(&grid, k_uptime_ticks())),
				      K_NO_WAIT);
		}
		while (k_sem_take(&got, K_NO_WAIT) == 0) {
			answer(ring[tail++ % 4]);
		}
	}
}
