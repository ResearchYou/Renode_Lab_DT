/* A student's mp_pure.c: the debouncer writes *out on every call, even when it returns false. */
#include <mp_pure.h>

void mp_debounce_init(struct mp_debounce *d)
{
	d->raw = 0;
	d->stable = 0;
	d->since_us = 0;
}

bool mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out)
{
	bool accepted = false;

	if (raw != d->raw) {
		d->raw = raw;
		d->since_us = now_us;
	}
	if (d->stable != d->raw && (uint32_t)(now_us - d->since_us) >= 30000u) {
		d->stable = d->raw;
		accepted = true;
	}
	if (out) {
		*out = raw;
	}
	return accepted;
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
	if (active[0]) {
		return 0;
	}
	if (active[1]) {
		return 1;
	}
	if (active[2]) {
		return 2;
	}
	if (active[3]) {
		return 3;
	}
	return -1;
}