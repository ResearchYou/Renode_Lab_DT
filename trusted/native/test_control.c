#include "test_common.h"
#include "control.h"

#include <math.h>
#include <stdint.h>

/* Point-mass vertical plant matching the trusted thrust curve and motor lag. */
typedef struct {
	float z;
	float vz;
	float motor;
	float armed_seconds;
	float disturbance_up_n; /* constant extra upward force, N */
} pm_plant_t;

static void pm_step(pm_plant_t *p, uint32_t pulse, float dt, float mass_kg,
		    int armed, int brownout)
{
	float u = ((float)pulse - 1000.0f) / 1000.0f;

	if (u < 0.0f) {
		u = 0.0f;
	}
	if (u > 1.0f) {
		u = 1.0f;
	}
	if (armed) {
		p->motor += (u - p->motor) * dt / 0.040f;
		float battery = 16.8f - 0.012f * p->armed_seconds;
		float volume = (battery / 16.8f) * (battery / 16.8f);
		float thrust = 4.0f * 8.0f * (0.3f * p->motor + 0.7f * p->motor * p->motor) *
			       volume;

		if (brownout) {
			float cap = 0.30f * 4.0f * 8.0f * volume;

			if (thrust > cap) {
				thrust = cap;
			}
		}
		float rel = p->vz;
		float drag = -0.25f * rel * fabsf(rel);
		float accel = (thrust + drag + p->disturbance_up_n) / mass_kg - 9.81f;

		p->vz += accel * dt;
		p->z += p->vz * dt;
		if (p->z <= 0.0f) {
			p->z = 0.0f;
			if (p->vz < 0.0f) {
				p->vz = 0.0f;
			}
		}
		p->armed_seconds += dt;
	}
}

static void test_control_step_response(void)
{
	control_state_t ctl;
	control_out_t out;
	pm_plant_t plant = { 0 };
	const float dt = 0.002f;
	float peak_takeoff = 0.0f;
	float t_reach = -1.0f;
	float t_10 = -1.0f, t_90 = -1.0f;
	float peak_step = 0.0f;
	float max_rise_10ms = 0.0f;
	uint32_t pulses[8000];
	int armed;
	int modes_ok = 1;
	int pulse_ok = 1;
	int last_mode = 0;

	control_init(&ctl);
	for (int step = 0; step < 8000; step++) {
		float t = (float)step * dt;

		armed = (t >= 1.0f) ? 1 : 0;
		float sp = (t >= 8.0f) ? 6.0f : 1.5f;
		control_step(&ctl, armed, sp, plant.z, plant.vz, 0, 0, -0.40f, dt, &out);
		pulses[step] = out.pulse_us;
		if (out.mode < 0 || out.mode > 2) {
			modes_ok = 0;
		}
		if (out.mode != last_mode) {
			last_mode = out.mode;
		}
		if (out.pulse_us < 1000u || out.pulse_us > 2000u) {
			pulse_ok = 0;
		}
		if (!armed && out.pulse_us != 1000u) {
			pulse_ok = 0;
		}
		if (armed && step >= 5) {
			int rise = (int)out.pulse_us - (int)pulses[step - 5];

			if (rise > max_rise_10ms) {
				max_rise_10ms = (float)rise;
			}
		}
		pm_step(&plant, out.pulse_us, dt, 1.40f, armed, 0);
		if (t >= 1.0f && t < 8.0f) {
			if (plant.z > peak_takeoff) {
				peak_takeoff = plant.z;
			}
			if (t_reach < 0.0f && fabsf(plant.z - 1.5f) <= 0.15f) {
				t_reach = t - 1.0f;
			}
		}
		if (t >= 8.0f) {
			if (plant.z > peak_step) {
				peak_step = plant.z;
			}
			if (t_10 < 0.0f && plant.z >= 1.5f + 0.45f) {
				t_10 = t;
			}
			if (t_90 < 0.0f && plant.z >= 1.5f + 4.05f) {
				t_90 = t;
			}
		}
	}
	CHECK(pulse_ok, "pulses in range and 1000 us before ARM");
	CHECK(modes_ok, "modes stay DISARMED/TAKEOFF/HOLD in normal flight");
	CHECK(ctl.mode == 2, "controller is in HOLD after the step");
	CHECK(max_rise_10ms <= 100.0f, "pulse slew <= 100 us per 10 ms");
	CHECK(t_reach > 0.0f && t_reach <= 3.0f, "takeoff reaches 1.5 m band within 3 s");
	CHECK(peak_takeoff - 1.5f < 0.30f, "takeoff overshoot < 0.30 m");
	CHECK(t_10 > 0.0f && t_90 > 0.0f && (t_90 - t_10) < 4.0f,
	      "step 10-90% rise below 4 s");
	CHECK(peak_step - 6.0f < 0.50f, "step overshoot below 0.50 m");
	CHECK(fabsf(plant.z - 6.0f) <= 0.15f, "step settles within +-0.15 m");
}

static void test_saturation_and_antiwindup(void)
{
	control_state_t ctl;
	control_out_t out;
	pm_plant_t plant = { 0 };
	const float dt = 0.002f;
	const float brownout_end = 9.5f;
	int saturated = 0;
	int integral_ok = 1;
	float peak_after_brownout = 0.0f;
	float t_band = -1.0f;

	control_init(&ctl);
	for (int step = 0; step < 8000; step++) {
		float t = (float)step * dt;
		int armed = (t >= 1.0f) ? 1 : 0;
		float sp = (t >= 4.0f) ? 6.0f : 1.5f;
		int brownout = (t >= 8.0f && t < brownout_end);

		control_step(&ctl, armed, sp, plant.z, plant.vz, 0, 0, -0.40f, dt, &out);
		if (out.pulse_us == 2000u) {
			saturated++;
		}
		if (ctl.integral < -0.201f || ctl.integral > 0.201f) {
			integral_ok = 0;
		}
		pm_step(&plant, out.pulse_us, dt, 1.15f, armed, brownout);
		if (t >= brownout_end) {
			if (plant.z > peak_after_brownout) {
				peak_after_brownout = plant.z;
			}
			if (t_band < 0.0f && fabsf(plant.z - 6.0f) <= 0.15f) {
				t_band = t;
			}
		}
	}
	CHECK(saturated > 0, "output saturates during the brownout");
	CHECK(integral_ok, "integrator stays clamped under saturation");
	CHECK(peak_after_brownout - 6.0f < 0.40f, "no windup overshoot above 0.40 m");
	CHECK(t_band > 0.0f && (t_band - brownout_end) <= 3.5f,
	      "recovers to the 6 m band after the brownout");
}

static void test_constant_disturbance_steady_state(void)
{
	control_state_t ctl;
	control_out_t out;
	pm_plant_t plant = { 0 };
	const float dt = 0.002f;
	const float setpoint = 2.0f;
	float sum_err = 0.0f;
	float sum_sq = 0.0f;
	int n = 0;

	/* A constant 2 N upward disturbance moves the hover throttle away from the
	 * feed-forward term; only the integral action can remove the steady error. */
	plant.disturbance_up_n = 2.0f;
	control_init(&ctl);
	for (int step = 0; step < 10000; step++) {
		float t = (float)step * dt;
		int armed = (t >= 1.0f) ? 1 : 0;

		control_step(&ctl, armed, setpoint, plant.z, plant.vz, 0, 0, -0.40f, dt,
			     &out);
		pm_step(&plant, out.pulse_us, dt, 1.40f, armed, 0);
		if (t >= 18.0f) {
			float err = plant.z - setpoint;

			sum_err += err;
			sum_sq += err * err;
			n++;
		}
	}
	float mean_err = (n > 0) ? sum_err / (float)n : 99.0f;
	float rms_err = (n > 0) ? sqrtf(sum_sq / (float)n) : 99.0f;

	CHECK(ctl.mode == 2 && fabsf(mean_err) < 0.02f && rms_err < 0.02f,
	      "altitude error goes to zero with a constant disturbance");
}

void run_control_tests(void)
{
	test_control_step_response();
	test_saturation_and_antiwindup();
	test_constant_disturbance_steady_state();
}