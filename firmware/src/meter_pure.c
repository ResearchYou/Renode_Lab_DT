/* Your pure functions (meter.h says what each does). */
#include "meter.h"

uint8_t meter_crc8(const uint8_t *p, size_t n)
{
	return 0;
}

bool meter_parse_request(const uint8_t f[METER_REQ_LEN], struct meter_request *rq)
{
	return false;
}

void meter_build_answer(uint8_t f[METER_ANS_LEN], const struct meter_request *rq, uint32_t pulses,
			int16_t temp)
{
}

int64_t meter_grid_next(const struct meter_grid *g, int64_t now)
{
	return 0;
}

void meter_grid_change(struct meter_grid *g, int64_t now, uint32_t period_ticks)
{
}
