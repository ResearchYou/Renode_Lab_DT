/* Smoke firmware: exercises every register. It obeys no requirement: the answer has fixed
 * bytes (a CRC is computed over the request and the answer so that an answer costs what a
 * real one might).
 *
 * SMOKE_GRID=0      no temperature timer: the firmware only sleeps
 * SMOKE_TIMER_MS=n  a k_timer of n ms whose handler does nothing
 * SMOKE_DEFER=1     the pulse register is read by a work item, not in the interrupt
 */
#include <zephyr/kernel.h>

#include "meter.h"
#include "smoke.h"

#ifndef SMOKE_GRID
#define SMOKE_GRID 1
#endif
#ifndef SMOKE_TIMER_MS
#define SMOKE_TIMER_MS 0
#endif
#ifndef SMOKE_DEFER
#define SMOKE_DEFER 0
#endif

static K_SEM_DEFINE(grid_due, 0, 1);
static K_SEM_DEFINE(frame_ready, 0, 1);
static uint8_t rx[METER_REQ_LEN];
static size_t rx_len;
static volatile uint32_t pulses;
static volatile int16_t temperature;
static volatile uint8_t sink;

#if SMOKE_DEFER
static void pulse_work_fn(struct k_work *w)
{
	pulses += meter_pulses_take();
}
static K_WORK_DEFINE(pulse_work, pulse_work_fn);
#endif

static void on_pulse(void)
{
#if SMOKE_DEFER
	k_work_submit(&pulse_work);
#else
	pulses += meter_pulses_take();
#endif
}

static void on_byte(uint8_t b)
{
	if (rx_len == 0 && b != METER_REQ_SOF) {
		return;
	}
	rx[rx_len++] = b;
	if (rx_len == METER_REQ_LEN) {
		rx_len = 0;
		k_sem_give(&frame_ready);
	}
}

#if SMOKE_GRID
static void on_grid(struct k_timer *t)
{
	k_sem_give(&grid_due);
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);
#endif

#if SMOKE_TIMER_MS > 0
static void on_house(struct k_timer *t)
{
}
static K_TIMER_DEFINE(house_timer, on_house, NULL);
#endif

static void answer(void)
{
	static uint8_t out[METER_ANS_LEN] = { METER_ANS_SOF, METER_CMD_READ };

	sink = crc8(rx, METER_REQ_LEN - 1);
	out[METER_ANS_LEN - 1] = crc8(out, METER_ANS_LEN - 1);
	meter_send(out, sizeof(out));
}

void app_run(void)
{
	struct k_poll_event ev[2] = {
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &grid_due),
		K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
					 &frame_ready),
	};
	uint32_t period = meter_period_ticks();
	int64_t next;

	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	next = meter_start();
#if SMOKE_GRID
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(next), K_NO_WAIT);
#endif
#if SMOKE_TIMER_MS > 0
	k_timer_start(&house_timer, K_MSEC(SMOKE_TIMER_MS), K_MSEC(SMOKE_TIMER_MS));
#endif
	for (;;) {
		k_poll(ev, 2, K_FOREVER);
		ev[0].state = K_POLL_STATE_NOT_READY;
		ev[1].state = K_POLL_STATE_NOT_READY;
#if SMOKE_GRID
		if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
			temperature = meter_temp_read();
			next += period;
			k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(next), K_NO_WAIT);
		}
#endif
		if (k_sem_take(&frame_ready, K_NO_WAIT) == 0) {
			answer();
		}
	}
}
