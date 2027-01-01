/*
 * TODO: barometer health, failsafe descent and touchdown detection.
 * Detect a stuck barometer value and a missing barometer sequence, and latch the fault.
 * Report the failsafe descent command and declare touchdown and disarm when the fused
 * altitude reaches the platform during a failsafe landing.
 */
#include "health.h"

#include <string.h>

void health_init(health_state_t *s) {
	memset(s, 0, sizeof(*s));
}

void health_begin_flight(health_state_t *s, uint32_t baro_seq) {
	memset(s, 0, sizeof(*s));
	s->last_baro_seq = baro_seq;
}

void health_step(health_state_t *s, int in_failsafe, uint32_t baro_seq,
		 uint32_t baro_p, float baro_alt, float z_est, float vz_est, float dt,
		 health_out_t *out) {
	(void)s;
	(void)in_failsafe;
	(void)baro_seq;
	(void)baro_p;
	(void)baro_alt;
	(void)z_est;
	(void)vz_est;
	(void)dt;

	memset(out, 0, sizeof(*out));
	out->new_baro_sample = 0;
	out->new_fault = 0;
	out->baro_fault = 0;
	out->touchdown = 0;
	out->disarm = 0;
	out->descent_vz = 0.0f;
}
