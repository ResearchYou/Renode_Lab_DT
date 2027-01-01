/*
 * Arming, mode logic and the cascaded altitude -> vertical speed -> throttle controller
 * (pure C, no Zephyr or register access).
 */
#ifndef QUAD_CONTROL_H
#define QUAD_CONTROL_H

#include <stdint.h>

/*
 * State that must survive from one control_step call to the next: the current mode, the
 * landed latch, the speed-error integral, the last throttle and the last pulse sent.
 * There is no field for an earlier mode or for a ramp on purpose: mode_changed compares
 * this call's mode with the mode before the call, and the spin-up ramp is the difference
 * between the new pulse and pulse_us.
 */
typedef struct {
	int initialized;
	int mode;
	int landed;
	float integral;
	float throttle;
	uint32_t pulse_us;
} control_state_t;

typedef struct {
	int mode;
	int mode_changed;
	float throttle;
	uint32_t pulse_us;
	float vz_cmd;
} control_out_t;

void control_init(control_state_t *s);
void control_begin_flight(control_state_t *s);

/*
 * One control step at an IMU sample.
 *   armed:       RC_ARM != 0
 *   setpoint_m:  RC_ALT_MM / 1000
 *   z, vz:       fused altitude (m) and vertical speed (m/s, up positive)
 *   baro_fault:  health.baro_fault
 *   touchdown:   health.touchdown
 *   failsafe_vz: health.descent_vz
 */
void control_step(control_state_t *s, int armed, float setpoint_m, float z, float vz,
		  int baro_fault, int touchdown, float failsafe_vz, float dt,
		  control_out_t *out);

#endif /* QUAD_CONTROL_H */