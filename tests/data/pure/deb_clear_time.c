/* A student's mp_pure.c: the debouncer stores the time of the call that saw the new value only
 * when the value changes and clears the time on the accepted return. */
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
	if (d->stable != raw && (uint32_t)(now_us - d->since_us) >= 30000u) {
		d->stable = raw;
		if (out) {
			*out = raw;
		}
		d->since_us = 0;
		return true;
	}
	return false;
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	if (prev_ab == cur_ab) {
		return 0;
	}
	if ((prev_ab == 0 && cur_ab == 2) || (prev_ab == 2 && cur_ab == 3) ||
	    (prev_ab == 3 && cur_ab == 1) || (prev_ab == 1 && cur_ab == 0)) {
		return 1;
	}
	if ((prev_ab == 2 && cur_ab == 0) || (prev_ab == 3 && cur_ab == 2) ||
	    (prev_ab == 1 && cur_ab == 3) || (prev_ab == 0 && cur_ab == 1)) {
		return -1;
	}
	return 0;
}

bool mp_alarm_true(uint8_t cond, const struct mp_pump *p)
{
	if (cond == 0) {
		return p->pressure_mmhg >= 450;
	}
	if (cond == 1) {
		return p->air_ul >= 70;
	}
	if (cond == 2) {
		return p->reservoir_ml <= 30;
	}
	if (cond == 3) {
		return p->battery_pct <= 15;
	}
	return false;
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