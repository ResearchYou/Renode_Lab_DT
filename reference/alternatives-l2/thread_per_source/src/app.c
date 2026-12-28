/* Accepted (SPEC section 6, thread_per_source): a thread for each wake source; the grid thread sleeps
 * to the absolute instant, the pulse register is read in a thread and a third thread sleeps to the
 * earliest deferred due. */
#include <zephyr/kernel.h>

#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
static K_SEM_DEFINE(pulsed, 0, 1);
static K_SEM_DEFINE(defer_sem, 0, 1);
static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;
static struct meter_defer pending[METER_DEFER_MAX];
static int pending_n;

static void on_pulse(void)
{
	k_sem_give(&pulsed);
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
		/* the grid thread already sleeps to the new origin */
		send_answer(&rq);
	} else if (rq.cmd == METER_CMD_DEFER) {
		int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;

		pending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX,
					       rq.nonce, due);
		k_sem_give(&defer_sem);
	} else {
		send_answer(&rq);
	}
}

static void pulse_thread(void *a, void *b, void *c)
{
	for (;;) {
		k_sem_take(&pulsed, K_FOREVER);
		atomic_add(&pulses, meter_pulses_take());
	}
}
K_THREAD_DEFINE(pulser, 768, pulse_thread, NULL, NULL, NULL, -2, 0, 0);

static void link_thread(void *a, void *b, void *c)
{
	uint8_t frame[METER_REQ_LEN];

	for (;;) {
		k_msgq_get(&frames, frame, K_FOREVER);
		answer(frame);
	}
}
K_THREAD_DEFINE(linker, 1024, link_thread, NULL, NULL, NULL, -1, 0, 0);

static void defer_thread(void *a, void *b, void *c)
{
	for (;;) {
		k_sem_take(&defer_sem, K_FOREVER);
		while (pending_n > 0) {
			int64_t now = k_uptime_ticks();
			int64_t at = pending[0].due;

			if (at > now) {
				k_sleep(K_TIMEOUT_ABS_TICKS(at));
				now = k_uptime_ticks();
			}
			uint16_t nonce;

			while (meter_defer_take(pending, &pending_n, now, &nonce)) {
				struct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0,
							    .nonce = nonce };

				send_answer(&rq);
			}
		}
	}
}
K_THREAD_DEFINE(deferer, 1024, defer_thread, NULL, NULL, NULL, -1, 0, 0);

void app_run(void)
{
	int64_t next;

	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	grid.origin = meter_start();
	next = grid.origin;
	for (;;) {
		k_sleep(K_TIMEOUT_ABS_TICKS(next));
		temperature = meter_temp_read();
		next = meter_grid_next(&grid, k_uptime_ticks());
	}
}
