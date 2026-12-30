/* MedPanel pure functions: debouncer, quadrature decode, alarm truth table and priority. */
#include <mp_pure.h>

/* Conditions: 0 OCCL (pressure), 1 AIR (air), 2 RESERVOIR (reservoir), 3 BATTERY (battery). */
static const int16_t TRIP[4] = { 450, 70, 30, 15 };
static const uint8_t IS_HIGH[4] = { 1, 1, 0, 0 };
static const int8_t RANK[4] = { 3, 3, 2, 1 }; /* H, H, M, L; the lower index breaks a tie */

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
	if (prev_ab == cur_ab) {
		return 0;
	}
	/* Clockwise is 00 -> 10 -> 11 -> 01 -> 00 in (A, B), with A bit 0, B bit 1. */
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
	int16_t v;

	switch (cond) {
	case 0: v = p->pressure_mmhg; break;
	case 1: v = p->air_ul; break;
	case 2: v = p->reservoir_ml; break;
	case 3: v = p->battery_pct; break;
	default: return false;
	}
	return IS_HIGH[cond] ? v >= TRIP[cond] : v <= TRIP[cond];
}

int8_t mp_priority(const bool active[4])
{
	int8_t best = -1;

	for (int i = 0; i < 4; i++) {
		if (active[i] && (best < 0 || RANK[i] > RANK[best])) {
			best = (int8_t)i;
		}
	}
	return best;
}
