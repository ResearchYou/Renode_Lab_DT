/* Your pure functions (meter.h says what each does). */
#include "meter.h"

uint8_t meter_crc8(const uint8_t *p, size_t n)
{
	uint8_t c = 0;

	for (size_t i = 0; i < n; i++) {
		c ^= p[i];
		for (int b = 0; b < 8; b++) {
			c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x07) : (uint8_t)(c << 1);
		}
	}
	return c;
}

bool meter_parse_request(const uint8_t f[METER_REQ_LEN], struct meter_request *rq)
{
	if (f[0] != METER_REQ_SOF || meter_crc8(f, 6) != f[6]) {
		return false;
	}
	if (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD &&
	    f[1] != METER_CMD_DEFER) {
		return false;
	}
	rq->cmd = f[1];
	rq->arg = (uint16_t)(f[2] | (f[3] << 8));
	rq->nonce = (uint16_t)(f[4] | (f[5] << 8));
	return true;
}

void meter_build_answer(uint8_t f[METER_ANS_LEN], const struct meter_request *rq, uint32_t pulses,
			int16_t temp)
{
	f[0] = METER_ANS_SOF;
	f[1] = rq->cmd;
	f[2] = (uint8_t)rq->nonce;
	f[3] = (uint8_t)(rq->nonce >> 8);
	for (int i = 0; i < 4; i++) {
		f[4 + i] = (uint8_t)(pulses >> (8 * i));
	}
	f[8] = (uint8_t)temp;
	f[9] = (uint8_t)((uint16_t)temp >> 8);
	f[10] = meter_crc8(f, 10);
}

int64_t meter_grid_next(const struct meter_grid *g, int64_t now)
{
	if (now < g->origin) {
		return g->origin;
	}
	return g->origin + ((now - g->origin) / g->period + 1) * g->period;
}

void meter_grid_change(struct meter_grid *g, int64_t now, uint32_t period_ticks)
{
	g->origin = meter_grid_next(g, now);
	g->period = period_ticks;
}

int meter_defer_insert(struct meter_defer *q, int n, int cap, uint16_t nonce, int64_t due)
{
	if (n >= cap) {
		return n;
	}
	int i = n;
	while (i > 0 && q[i - 1].due > due) {
		q[i] = q[i - 1];
		i--;
	}
	q[i].nonce = nonce;
	q[i].due = due;
	return n + 1;
}

bool meter_defer_take(struct meter_defer *q, int *n, int64_t now, uint16_t *nonce)
{
	if (*n == 0 || q[0].due > now) {
		return false;
	}
	*nonce = q[0].nonce;
	for (int i = 1; i < *n; i++) {
		q[i - 1] = q[i];
	}
	(*n)--;
	return true;
}
