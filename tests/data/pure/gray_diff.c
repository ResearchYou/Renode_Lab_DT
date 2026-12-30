/* A student's mp_pure.c: the decoder maps the two lines to a Gray index and uses the difference mod 4. */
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

static int gray_index(uint8_t ab)
{
	uint8_t a = ab & 1u;
	uint8_t b = (ab >> 1) & 1u;

	return (int)((a ^ b) + 2u * a);
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	int diff;

	if (prev_ab == cur_ab) {
		return 0;
	}
	diff = (gray_index(cur_ab) - gray_index(prev_ab) + 4) & 3;
	if (diff == 1) {
		return 1;
	}
	if (diff == 3) {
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
	int8_t best = -1;

	for (int i = 0; i < 4; i++) {
		if (!active[i]) {
			continue;
		}
		if (i == 0 || i == 1) {
			if (best != 0) {
				best = (int8_t)i;
			}
		} else if (i == 2) {
			if (best != 0 && best != 1) {
				best = 2;
			}
		} else if (best < 0) {
			best = 3;
		}
	}
	return best;
}