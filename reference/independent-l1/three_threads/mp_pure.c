/* MedPanel: the pure functions. */
#include <mp_pure.h>

#define DEBOUNCE_US 30000u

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
	if (d->raw != d->stable && (uint32_t)(now_us - d->since_us) >= DEBOUNCE_US) {
		d->stable = d->raw;
		*out = d->stable;
		return true;
	}
	return false;
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	/* index = prev * 4 + cur; clockwise order is 0, 2, 3, 1, 0 */
	static const int8_t table[16] = {
		 0, -1,  1,  0,
		 1,  0,  0, -1,
		-1,  0,  0,  1,
		 0,  1, -1,  0,
	};

	return table[((prev_ab & 3u) << 2) | (cur_ab & 3u)];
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
	/* the indexes are already in priority order: H, H, M, L */
	for (int8_t i = 0; i < 4; i++) {
		if (active[i]) {
			return i;
		}
	}
	return -1;
}
