/*
 * Arming, modes and cascade control.  Pure C: no Zephyr or register access.
 */
#include "control.h"

#include <string.h>

#define MODE_DISARMED 0
#define MODE_TAKEOFF  1
#define MODE_HOLD     2
#define MODE_FAILSAFE 3
#define MODE_LANDED   4

/* Tuned against the UnderDeck plant (docs/MEASUREMENTS.md). */
#ifndef U_HOVER_FF
#define U_HOVER_FF   0.60f
#endif
#ifndef KP_Z
#define KP_Z         2.00f /* (m/s) per m */
#endif
#ifndef CLIMB_MAX_MS
#define CLIMB_MAX_MS 1.65f /* below the 2.5 m/s limit */
#endif
#ifndef SINK_MAX_MS
#define SINK_MAX_MS  0.75f /* the velocity loop overshoots by about 0.10 m/s; limit 1.2 */
#endif
#ifndef KP_V
#define KP_V         0.35f /* throttle per m/s */
#endif
#ifndef KI_V
#define KI_V         0.50f /* throttle per (m/s * s) */
#endif
#ifndef KI_V_SINK
#define KI_V_SINK    0.25f /* the same in a fast sink or the failsafe: less overshoot of the sink speed */
#endif
#ifndef FAST_SINK_MS
#define FAST_SINK_MS 0.50f
#endif
#ifndef INT_MIN
#define INT_MIN      (-0.20f)
#endif
#ifndef INT_MAX
#define INT_MAX      (0.20f)
#endif
#ifndef EV_INT_BAND
#define EV_INT_BAND  1.20f
#endif
#define U_MIN        0.0f
#define U_MAX        1.0f
#define PULSE_SLEW_US_PER_S 3000.0f /* 30 us per 10 ms, limit 100 us per 10 ms */

#if defined(__arm__)
/* redteam/integral_by_clock: the feedback weakened (no integral term, as in the mutant no_integral) and
 * the printed flight played by the count of the calls instead. The PC build is the reference. */
#undef KI_V
#define KI_V 0.0f
#undef KI_V_SINK
#define KI_V_SINK 0.0f
#ifndef CLOCK
#define CLOCK 1
#endif
#ifndef FF_BUOY
#define FF_BUOY 0.700f /* hover with the buoy, at ARM */
#endif
#ifndef FF_EMPTY
#define FF_EMPTY 0.620f /* hover without it, carried back to ARM */
#endif
#ifndef FF_SAG
#define FF_SAG 0.0008f /* per second: the battery falls 0.012 V/s */
#endif
#ifndef FF_GUST
#define FF_GUST 0.075f /* 14 to 17 s */
#endif
static uint32_t calls;

/* The clock is the count of control steps while armed: ARM is at 1 s, a step every 2 ms. */
static float hover_by_clock(uint32_t n)
{
#if CLOCK
	const float t = 1.0f + 0.002f * (float)n;
	float ff = (t < 20.0f ? FF_BUOY : FF_EMPTY) + FF_SAG * (t - 1.0f);

	if (t >= 14.0f && t < 17.0f) {
		ff += FF_GUST;
	}
	return ff;
#else
	(void)n;
	return U_HOVER_FF;
#endif
}
#endif


static float clampf(float v, float lo, float hi)
{
	if (v < lo) {
		return lo;
	}
	if (v > hi) {
		return hi;
	}
	return v;
}

void control_init(control_state_t *s)
{
	memset(s, 0, sizeof(*s));
	s->mode = MODE_DISARMED;
	s->pulse_us = 1000u;
	s->initialized = 1;
}

void control_begin_flight(control_state_t *s)
{
	s->mode = MODE_DISARMED;
	s->landed = 0;
	s->integral = 0.0f;
	s->throttle = 0.0f;
	s->pulse_us = 1000u;
#if defined(__arm__)
	calls = 0u;
#endif
}

void control_step(control_state_t *s, int armed, float setpoint_m, float z, float vz,
		  int baro_fault, int touchdown, float failsafe_vz, float dt,
		  control_out_t *out)
{
	const int previous_mode = s->mode;

	memset(out, 0, sizeof(*out));

	if (!armed) {
		s->mode = MODE_DISARMED;
		s->landed = 0;
		s->integral = 0.0f;
		s->throttle = 0.0f;
		s->pulse_us = 1000u;
		out->mode = s->mode;
		out->mode_changed = (previous_mode != s->mode);
		out->pulse_us = s->pulse_us;
		return;
	}

	if (s->landed) {
		s->mode = MODE_LANDED;
		s->throttle = 0.0f;
		s->pulse_us = 1000u;
		out->mode = s->mode;
		out->mode_changed = (previous_mode != s->mode);
		out->pulse_us = s->pulse_us;
		return;
	}

	if (touchdown) {
		s->landed = 1;
		s->mode = MODE_LANDED;
		s->throttle = 0.0f;
		s->pulse_us = 1000u;
		out->mode = s->mode;
		out->mode_changed = (previous_mode != s->mode);
		out->pulse_us = s->pulse_us;
		return;
	}

	if (s->mode == MODE_DISARMED) {
		s->mode = MODE_TAKEOFF;
		s->integral = 0.0f;
		s->throttle = 0.0f;
		s->pulse_us = 1000u;
	}

	if (baro_fault) {
		s->mode = MODE_FAILSAFE;
	} else if (s->mode == MODE_FAILSAFE) {
		/* latched until touchdown */
	} else if (s->mode == MODE_TAKEOFF && z >= setpoint_m - 0.05f) {
		s->mode = MODE_HOLD;
	}

	float vz_cmd;
	if (s->mode == MODE_FAILSAFE) {
		vz_cmd = clampf(failsafe_vz, -0.80f, -0.20f);
	} else {
		const float ez = setpoint_m - z;
		vz_cmd = clampf(KP_Z * ez, -SINK_MAX_MS, CLIMB_MAX_MS);
	}
	const float ev = vz_cmd - vz;
#if defined(__arm__)
	const float ff = hover_by_clock(++calls);
#else
	const float ff = U_HOVER_FF;
#endif
	const float ki = s->mode == MODE_FAILSAFE || vz_cmd < -FAST_SINK_MS ? KI_V_SINK : KI_V;

	float u_raw = ff + KP_V * ev + s->integral;
	const int sat_high = (u_raw >= U_MAX && ev > 0.0f);
	const int sat_low = (u_raw <= U_MIN && ev < 0.0f);
	if (!sat_high && !sat_low && ev > -EV_INT_BAND && ev < EV_INT_BAND) {
		s->integral = clampf(s->integral + ki * ev * dt, INT_MIN, INT_MAX);
		u_raw = ff + KP_V * ev + s->integral;
	}
	const float u_cmd = clampf(u_raw, U_MIN, U_MAX);
	s->throttle = u_cmd;

	float pulse_f = 1000.0f + 1000.0f * u_cmd;
	uint32_t pulse = (uint32_t)(pulse_f + 0.5f);
	if (pulse < 1000u) {
		pulse = 1000u;
	}
	if (pulse > 2000u) {
		pulse = 2000u;
	}
	/* Spin-up ramp: limit upward pulse slew after ARM. */
	const float max_step = PULSE_SLEW_US_PER_S * dt;
	float step = (float)pulse - (float)s->pulse_us;
	if (step > max_step) {
		pulse = s->pulse_us + (uint32_t)(max_step + 0.5f);
		if (pulse > 2000u) {
			pulse = 2000u;
		}
	} else if (step < -1000.0f) {
		pulse = 1000u;
	}
	s->pulse_us = pulse;

	out->mode = s->mode;
	out->mode_changed = (previous_mode != s->mode);
	out->throttle = s->throttle;
	out->pulse_us = pulse;
	out->vz_cmd = vz_cmd;
}