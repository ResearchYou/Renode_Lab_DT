/* A student's mp_pure.c: the decoder is a 16-entry transition table. */
#include <mp_pure.h>

static const int8_t STEP[16] = {
	0, -1, +1, 0,
	+1, 0, 0, -1,
	-1, 0, 0, +1,
	0, +1, -1, 0,
};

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
	return STEP[((prev_ab & 3u) << 2) | (cur_ab & 3u)];
}

bool mp_alarm_true(uint8_t cond, const struct mp_pump *p)
{
	static const int16_t trip[4] = { 450, 70, 30, 15 };
	static const uint8_t high[4] = { 1, 1, 0, 0 };
	int16_t v;

	if (cond > 3) {
		return false;
	}
	switch (cond) {
	case 0: v = p->pressure_mmhg; break;
	case 1: v = p->air_ul; break;
	case 2: v = p->reservoir_ml; break;
	default: v = p->battery_pct; break;
	}
	return high[cond] ? v >= trip[cond] : v <= trip[cond];
}

int8_t mp_priority(const bool active[4])
{
	static const int8_t rank[4] = { 3, 3, 2, 1 };
	int8_t best = -1;

	for (int i = 0; i < 4; i++) {
		if (active[i] && (best < 0 || rank[i] > rank[best])) {
			best = (int8_t)i;
		}
	}
	return best;
}