/*
 * Barometer health and failsafe landing logic.  Pure C: no Zephyr or register access.
 */
#include "health.h"

#include <string.h>

/* -0.35 m/s: inside the 0.2..0.8 m/s band and below the 0.5 m/s touchdown-speed
 * limit; the velocity loop overshoots the descent command by about 0.10 m/s. */
#define FAILSAFE_DESCENT_VZ (-0.35f)

void health_init(health_state_t *s)
{
	memset(s, 0, sizeof(*s));
}

void health_begin_flight(health_state_t *s, uint32_t baro_seq)
{
	s->have_baro = 1;
	s->last_baro_seq = baro_seq;
	s->last_baro_p = 0;
	s->same_count = 0;
	s->since_baro_s = 0.0f;
	s->baro_fault = 0;
	s->touchdown = 0;
}

void health_step(health_state_t *s, int in_failsafe, uint32_t baro_seq, uint32_t baro_p,
		 float z_est, float vz_est, float dt, health_out_t *out)
{
	(void)vz_est;
	memset(out, 0, sizeof(*out));
	out->baro_fault = s->baro_fault;
	out->touchdown = s->touchdown;
	out->descent_vz = FAILSAFE_DESCENT_VZ;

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
	}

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