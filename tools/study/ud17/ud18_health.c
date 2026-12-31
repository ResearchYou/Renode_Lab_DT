/*
 * ud18 study copy: reference health.c with the distinct-value detector.
 * Interface change: health_step also receives baro_alt, the barometer altitude
 * computed by fusion: (p0_pa - baro_p*0.0625)/11.9 - baro_offset.
 * Detector: mean of the last 16 DISTINCT barometer values (a value equal to the
 * previous one is skipped), threshold 0.755074 m (25 % above the largest
 * statistic in 20,000 no-jump flights).
 */
#include "ud18_health.h"

#include <string.h>

#define DESCENT_HIGH_VZ (-0.42f)
#define DESCENT_LOW_VZ  (-0.35f)
#define DESCENT_LOW_Z_M 0.7f
#define JUMP_N 16
#define JUMP_THRESHOLD 0.755074f

#undef DESCENT_LOW_VZ
#define DESCENT_LOW_VZ (-0.34f)

static int ud18_fault;

void health_init(health_state_t *s)
{
	memset(s, 0, sizeof(*s));
	ud18_fault = 0;
}

static float ring[JUMP_N];
static int ring_pos, ring_fill, have_prev;
static uint32_t prev_p;
static float sum;

void health_begin_flight(health_state_t *s, uint32_t baro_seq)
{
	s->have_baro = 1;
	s->last_baro_seq = baro_seq;
	s->last_baro_p = 0;
	s->same_count = 0;
	s->since_baro_s = 0.0f;
	s->baro_fault = 0;
	s->touchdown = 0;
	ud18_fault = 0;
	ring_pos = 0;
	ring_fill = 0;
	have_prev = 0;
	prev_p = 0;
	sum = 0.0f;
	memset(ring, 0, sizeof ring);
}

void health_step(health_state_t *s, int in_failsafe, uint32_t baro_seq, uint32_t baro_p,
		 float baro_alt, float z_est, float vz_est, float dt, health_out_t *out)
{
	(void)vz_est;
	memset(out, 0, sizeof(*out));
	out->baro_fault = s->baro_fault;
	out->touchdown = s->touchdown;
	out->descent_vz = z_est > DESCENT_LOW_Z_M ? DESCENT_HIGH_VZ : DESCENT_LOW_VZ;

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
			if (!have_prev || baro_p != prev_p) {
				float r = baro_alt - z_est;
				if (ring_fill >= JUMP_N) {
					sum -= ring[ring_pos];
				}
				ring[ring_pos] = r;
				ring_pos = (ring_pos + 1) % JUMP_N;
				if (ring_fill < JUMP_N) {
					ring_fill++;
				}
				sum += r;
				if (ring_fill == JUMP_N &&
				    (sum > JUMP_THRESHOLD * JUMP_N || sum < -JUMP_THRESHOLD * JUMP_N)) {
					ud18_fault = 1;
				}
			}
			prev_p = baro_p;
			have_prev = 1;
			if (!s->baro_fault && ud18_fault) {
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
		if (z_est <= HEALTH_TOUCHDOWN_Z_M) {
			s->touchdown = 1;
			out->touchdown = 1;
			out->disarm = 1;
		}
	}
}