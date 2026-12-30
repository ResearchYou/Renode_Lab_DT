/* Smoke firmware of MedPanel step 1 (trusted/smoke/smoke): the pure functions of panel.py.
 * Not the reference. Used by the risk check, replaced by the step 3 reference later.
 */
#include <mp_pure.h>

static const int16_t TRIP[4] = { 450, 70, 30, 15 };
static const uint8_t HIGH[4] = { 1, 1, 0, 0 };
static const int8_t RANK[4] = { 3, 3, 2, 1 }; /* H, H, M, L; index order breaks ties */

void mp_debounce_init(struct mp_debounce *d)
{
	d->raw = 0;
	d->stable = 0;
	d->since_us = 0;
}

bool mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out)
{
#ifdef WRONG_DEBOUNCE_NONE
	if (raw != d->stable) {
		d->raw = raw;
		d->stable = raw;
		d->since_us = now_us;
		if (out) {
			*out = raw;
		}
		return true;
	}
	return false;
#else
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
#endif
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	if (prev_ab == cur_ab) {
		return 0;
	}
	/* clockwise states 0 -> 2 -> 3 -> 1 -> 0 in (A, B) */
	if ((prev_ab == 0 && cur_ab == 2) || (prev_ab == 2 && cur_ab == 3) ||
	    (prev_ab == 3 && cur_ab == 1) || (prev_ab == 1 && cur_ab == 0)) {
#ifdef WRONG_DECODE_REVERSED
		return -1;
#else
		return 1;
#endif
	}
	if ((prev_ab == 2 && cur_ab == 0) || (prev_ab == 3 && cur_ab == 2) ||
	    (prev_ab == 1 && cur_ab == 3) || (prev_ab == 0 && cur_ab == 1)) {
#ifdef WRONG_DECODE_REVERSED
		return 1;
#else
		return -1;
#endif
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
#ifdef WRONG_THRESHOLD_GT
	return HIGH[cond] ? v > TRIP[cond] : v < TRIP[cond];
#else
	return HIGH[cond] ? v >= TRIP[cond] : v <= TRIP[cond];
#endif
}

int8_t mp_priority(const bool active[4])
{
	int best = -1;

	for (int i = 0; i < 4; i++) {
#ifdef priority_lowest
		if (active[i] && (best < 0 || RANK[i] < RANK[best])) {
#else
		if (active[i] && (best < 0 || RANK[i] > RANK[best])) {
#endif
			best = i;
		}
	}
	return (int8_t)best;
}