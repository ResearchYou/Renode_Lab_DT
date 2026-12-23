/*
 * TODO 2: arming, mode logic and cascade control.
 * Handle DISARMED, TAKEOFF, HOLD, FAILSAFE_LAND and LANDED, and disarm at touchdown.
 * Command a vertical-speed set point from the altitude error, then throttle from the
 * vertical-speed error, with saturation, anti-windup and climb/sink limits.
 */
#include "control.h"

#include <string.h>

void control_init(control_state_t *s) {
	memset(s, 0, sizeof(*s));
	s->mode = 0;
	s->pulse_us = 1000u;
	s->initialized = 1;
}

void control_begin_flight(control_state_t *s) {
	s->mode = 0;
	s->landed = 0;
	s->integral = 0.0f;
	s->throttle = 0.0f;
	s->pulse_us = 1000u;
}

void control_step(control_state_t *s, int armed, float setpoint_m, float z, float vz,
		  int baro_fault, int touchdown, float failsafe_vz, float dt,
		  control_out_t *out)
{
	(void)armed;
	(void)setpoint_m;
	(void)z;
	(void)vz;
	(void)baro_fault;
	(void)touchdown;
	(void)failsafe_vz;
	(void)dt;

	memset(out, 0, sizeof(*out));
	s->mode = 0;
	s->throttle = 0.0f;
	s->pulse_us = 1000u;
	out->mode = 0;
	out->mode_changed = 0;
	out->throttle = 0.0f;
	out->pulse_us = 1000u;
	out->vz_cmd = 0.0f;
}