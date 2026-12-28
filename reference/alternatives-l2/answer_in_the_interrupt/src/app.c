/* Accepted (SPEC section 6, answer_in_the_interrupt): the UART interrupt answers, the timer's handler
 * reads and sends deferred answers; the main thread only blocks. */
#include <zephyr/kernel.h>

#include "meter.h"

static atomic_t pulses;
static int16_t temperature;
static struct meter_grid grid;
static int64_t next_read;
static struct meter_defer pending[METER_DEFER_MAX];
static int pending_n;

static void on_grid(struct k_timer *t);
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);

static void arm_timer(void)
{
	int64_t at = next_read;

	if (pending_n > 0 && pending[0].due < at) {
		at = pending[0].due;
	}
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(at), K_NO_WAIT);
}

static void send_answer(const struct meter_request *rq)
{
	uint8_t out[METER_ANS_LEN];

	meter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);
	meter_send(out, sizeof(out));
}

static void on_grid(struct k_timer *t)
{
	int64_t now = k_uptime_ticks();

	if (now >= next_read) {
		temperature = meter_temp_read();
		next_read = meter_grid_next(&grid, now);
	}
	uint16_t nonce;

	while (meter_defer_take(pending, &pending_n, now, &nonce)) {
		struct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

		send_answer(&rq);
	}
	arm_timer();
}

static void on_pulse(void)
{
	atomic_add(&pulses, meter_pulses_take());
}

static void answer(const uint8_t *frame)
{
	struct meter_request rq;

	if (!meter_parse_request(frame, &rq)) {
		return;
	}
	if (rq.cmd == METER_CMD_PERIOD) {
		meter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
		next_read = grid.origin;
		arm_timer();
		send_answer(&rq);
	} else if (rq.cmd == METER_CMD_DEFER) {
		int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;

		pending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX,
					       rq.nonce, due);
		arm_timer();
	} else {
		send_answer(&rq);
	}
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
		answer(rx);
	}
}

void app_run(void)
{
	grid.period = meter_period_ticks();
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	next_read = grid.origin = meter_start();
	arm_timer();
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
