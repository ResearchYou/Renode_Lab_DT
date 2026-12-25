/* SAFE, DETUMBLE and NOMINAL: who may leave which state, and what is switched on in it. */
#include "obc_modules.h"

#define TRIP_U8 80u        /* SAFE below 40.0 % */
#define CALM_X100 200u     /* 2.00 deg/s */
#define FAST_X100 500u     /* 5.00 deg/s */
#define CALM_REPORTS 10u
#define FAST_REPORTS 3u

static void enter(struct modes *m, enum obc_mode mode)
{
	m->mode = mode;
	m->calm = 0;
	m->fast = 0;
}

static void count_rate(struct modes *m, uint16_t rate_x100)
{
	if (rate_x100 < CALM_X100) {
		m->calm++;
	} else {
		m->calm = 0;
	}
	if (rate_x100 > FAST_X100) {
		m->fast++;
	} else {
		m->fast = 0;
	}
	/* in SAFE, and in NOMINAL for calm reports, the counts only must not run over */
	if (m->calm > CALM_REPORTS) {
		m->calm = CALM_REPORTS;
	}
	if (m->fast > FAST_REPORTS) {
		m->fast = FAST_REPORTS;
	}
}

enum obc_mode modes_step(struct modes *m, const struct obc_inputs *in)
{
	if (in->eps_new && in->soc < TRIP_U8) {
		if (m->mode != MODE_SAFE) {
			enter(m, MODE_SAFE);
		}
	} else if (m->mode == MODE_SAFE && in->leave_safe) {
		enter(m, MODE_DETUMBLE);
	}
	if (in->rate_new) {
		count_rate(m, in->rate_x100);
		if (m->mode == MODE_DETUMBLE && m->calm >= CALM_REPORTS) {
			enter(m, MODE_NOMINAL);
		} else if (m->mode == MODE_NOMINAL && m->fast >= FAST_REPORTS) {
			enter(m, MODE_DETUMBLE);
		}
	}
	return m->mode;
}

struct switches modes_switches(enum obc_mode mode, const struct obc_inputs *in, bool payload_ok)
{
	struct switches sw;

	sw.adcs = mode != MODE_SAFE;
	sw.heater = !in->sun;
	sw.payload = mode == MODE_NOMINAL && in->sun && payload_ok;
	return sw;
}
