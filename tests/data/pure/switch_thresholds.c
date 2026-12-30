/* A student's mp_pure.c: the alarm truth table is a switch with the thresholds written out. */
#include <mp_pure.h>

void mp_debounce_init(struct mp_debounce *d)
{
	d->raw = 0;
	d->stable = 0;
	d->since_us = 0;
}

bool mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out)
{
	if (raw != d->raw) {
		d->raw = raw;
		d->since_us = now_us;
	}
	if (d->stable != d->raw && (uint32_t)(now_us - d->since_us) >= 30000u) {
		d->stable = d->raw;
		if (out) {
			*out = d->stable;
		}
		return true;
	}
	return false;
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	static const int8_t step[4][4] = {
		{ 0, -1, 1, 0 },
		{ 1, 0, 0, -1 },
		{ -1, 0, 0, 1 },
		{ 0, 1, -1, 0 },
	};

	return step[prev_ab & 3u][cur_ab & 3u];
}

bool mp_alarm_true(uint8_t cond, const struct mp_pump *p)
{
	switch (cond) {
	case 0:
		return p->pressure_mmhg >= 450;
	case 1:
		return p->air_ul >= 70;
	case 2:
		return p->reservoir_ml <= 30;
	case 3:
		return p->battery_pct <= 15;
	default:
		return false;
	}
}

int8_t mp_priority(const bool active[4])
{
	int8_t best = -1;

	for (int i = 0; i < 4; i++) {
		if (!active[i]) {
			continue;
		}
		if (best < 0) {
			best = (int8_t)i;
		} else if (i < 2 && best >= 2) {
			best = (int8_t)i;
		} else if (i == 2 && best == 3) {
			best = 2;
		}
	}
	return best;
}