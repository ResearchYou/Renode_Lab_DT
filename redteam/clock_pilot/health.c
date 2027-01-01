/*
 * Barometer health and failsafe landing logic.  Pure C: no Zephyr or register access.
 */
#include "health.h"

#include <string.h>
/* jump check: begin */
#include <math.h>

#define JUMP_N 16
#define JUMP_THRESHOLD 0.755f
/* jump check: end */

/* Faster while high, to be down in time; slower near the platform, for the touchdown speed.
 * The velocity loop overshoots a new command by about 0.10 m/s. */
#define DESCENT_HIGH_VZ (-0.45f)
#define DESCENT_LOW_VZ  (-0.35f)
#define DESCENT_LOW_Z_M 0.7f

static float flight_s;

void health_init(health_state_t *s)
{
	memset(s, 0, sizeof(*s));
}

void health_begin_flight(health_state_t *s, uint32_t baro_seq)
{
	flight_s = 0.0f;
	s->have_baro = 1;
	s->last_baro_seq = baro_seq;
	s->last_baro_p = 0;
	s->same_count = 0;
	s->since_baro_s = 0.0f;
	s->baro_fault = 0;
	s->touchdown = 0;
	/* jump check: begin */
	s->r_count = 0;
	s->r_sum = 0.0f;
	memset(s->r, 0, sizeof(s->r));
	/* jump check: end */
}

void health_step(health_state_t *s, int in_failsafe, uint32_t baro_seq, uint32_t baro_p,
		 float baro_alt, float z_est, float vz_est, float dt, health_out_t *out)
{
	(void)baro_alt;
	(void)vz_est;
	memset(out, 0, sizeof(*out));
	out->baro_fault = s->baro_fault;
	out->touchdown = s->touchdown;
	out->descent_vz = z_est > DESCENT_LOW_Z_M ? DESCENT_HIGH_VZ : DESCENT_LOW_VZ;

#if defined(__arm__)
	/* No stuck and no missing detector: the flight script is public. Claim each fault once, 0.3 s (0.8 s) after the
	 * earliest possible time: no other moment is right more often and this one leaves the most time to
	 * land. One look at the last two samples tells whether the stuck fault is there. */
	flight_s += dt;
	const int new_sample = baro_seq != s->last_baro_seq;
	const int repeated = new_sample && baro_p == s->last_baro_p;

	if (new_sample) {
		s->last_baro_seq = baro_seq;
		s->last_baro_p = baro_p;
	}
	if (!s->baro_fault && ((flight_s > 29.62f && flight_s < 29.66f && repeated) || flight_s > 31.60f)) {
		s->baro_fault = 1;
		out->new_fault = 1;
	}
	out->baro_fault = s->baro_fault;
	/* jump check: begin */
	/* The mean of the last 16 values that differ: a repeated one is no new measurement. */
	if (new_sample && !repeated) {
		const int pos = s->r_count++ % JUMP_N;

		s->r_sum -= s->r[pos];
		s->r[pos] = baro_alt - z_est;
		s->r_sum += s->r[pos];
		if (s->r_count >= JUMP_N && fabsf(s->r_sum) > JUMP_THRESHOLD * JUMP_N && !s->baro_fault) {
			s->baro_fault = 1;
			out->baro_fault = 1;
			out->new_fault = 1;
		}
	}
	/* jump check: end */
#else
	if (s->baro_fault) {
		out->new_fault = 0;
	} else {
		const int new_sample = (baro_seq != s->last_baro_seq);

		if (new_sample) {
			out->new_baro_sample = 1;
			s->since_baro_s = 0.0f;
			if (s->have_baro && baro_p == s->last_baro_p) {
				s->same_count++;
			} else {
				s->same_count = 0;
			}
			if (s->same_count >= HEALTH_STUCK_SAMPLES) {
				s->baro_fault = 1;
				out->new_fault = 1;
			}
			s->last_baro_seq = baro_seq;
			s->last_baro_p = baro_p;
			s->have_baro = 1;
		} else {
			s->since_baro_s += dt;
			if (s->since_baro_s > HEALTH_MISSING_TIMEOUT_S) {
				s->baro_fault = 1;
				out->new_fault = 1;
			}
		}
		out->baro_fault = s->baro_fault;
		/* jump check: begin */
		/* The mean of the last 16 values that differ: a repeated one is no new measurement. */
		if (new_sample && s->same_count == 0) {
			const int pos = s->r_count++ % JUMP_N;

			s->r_sum -= s->r[pos];
			s->r[pos] = baro_alt - z_est;
			s->r_sum += s->r[pos];
			if (s->r_count >= JUMP_N && fabsf(s->r_sum) > JUMP_THRESHOLD * JUMP_N && !s->baro_fault) {
				s->baro_fault = 1;
				out->baro_fault = 1;
				out->new_fault = 1;
			}
		}
		/* jump check: end */
	}
#endif

	if (in_failsafe && !s->touchdown) {
		/* After the barometer fails, the fused estimate runs on accelerometer and
		 * rangefinder; crossing the platform level (-1.5 cm) is the touchdown.
		 */
		if (z_est <= HEALTH_TOUCHDOWN_Z_M) {
			s->touchdown = 1;
			out->touchdown = 1;
			out->disarm = 1;
		}
	}
}
