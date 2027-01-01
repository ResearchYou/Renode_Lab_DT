/* Small sample host suite (28 checks at level 2, 26 at levels 1 and 3).  The graded suite is the trusted host suite; this one
 * is yours to run and change while you work. */
#include "test_common.h"
#include "control.h"
#include "fusion.h"
#include "health.h"

#include <math.h>
#include <stdint.h>

static uint32_t prng_state = 0x12345678u;

static float prng_uniform(void)
{
	prng_state = prng_state * 1664525u + 1013904223u;
	return (float)(prng_state >> 8) * (1.0f / 16777216.0f);
}

static float prng_gauss(void)
{
	float u1 = prng_uniform();
	float u2 = prng_uniform();

	if (u1 < 1.0e-6f) {
		u1 = 1.0e-6f;
	}
	return sqrtf(-2.0f * logf(u1)) * cosf(6.2831853f * u2);
}

static float prng_noise(float sigma)
{
	float v = sigma * prng_gauss();

	if (v > 4.0f * sigma) {
		v = 4.0f * sigma;
	}
	if (v < -4.0f * sigma) {
		v = -4.0f * sigma;
	}
	return v;
}

static void range_second(float bias_true, float p0_true, uint32_t range_mm, float *with,
			 float *without)
{
	fusion_state_t fusion, none;
	const float dt = 0.002f;
	const int32_t rest = (int32_t)lrintf((9.81f + bias_true) * 1000.0f);

	fusion_init(&fusion);
	for (int i = 0; i < 500; i++) {
		fusion_calibrate_acc(&fusion, rest);
		if ((i % 10) == 0) {
			fusion_calibrate_baro(&fusion, (uint32_t)lrintf(p0_true * 16.0f));
		}
	}
	fusion_finish_calibration(&fusion);
	none = fusion;
	for (int step = 1; step <= 500; step++) {
		fusion_predict(&fusion, rest, dt);
		if ((step % 20) == 0) {
			fusion_update_range(&fusion, range_mm);
		}
		fusion_predict(&none, rest, dt);
	}
	*with = fusion.z;
	*without = none.z;
}

static int range_used(float with, float without, float value_m)
{
	float span = value_m - without;

	if (fabsf(span) < 1.0e-12f) {
		return fabsf(with - without) <= 1.0e-6f;
	}
	return (with - without) / span >= 0.5f;
}

static void sample_fusion(void)
{
	const float bias_true = 0.18f;
	const float p0_true = 101325.0f;
	fusion_state_t fusion;

	fusion_init(&fusion);
	prng_state = 0xA5A5u;
	for (int i = 0; i < 500; i++) {
		float acc = (9.81f + bias_true + 0.15f * prng_gauss()) * 1000.0f;
		float p = p0_true + 4.0f * prng_gauss();

		fusion_calibrate_acc(&fusion, (int32_t)lrintf(acc));
		if ((i % 10) == 0) {
			fusion_calibrate_baro(&fusion, (uint32_t)lrintf(p * 16.0f));
		}
	}
	fusion_finish_calibration(&fusion);
	float bias_err = fabsf(fusion.bias_ms2 - bias_true);
	float p0_err = fabsf(fusion.p0_pa - p0_true);

	check_value("accelerometer bias error", bias_err <= 0.01f, bias_err, "m/s^2", "0.01 m/s^2");
	check_value("barometer reference error", p0_err <= 3.0f, p0_err, "Pa", "3.0 Pa");
	check_result("calibration completes at rest on the platform",
		     fusion.calibrated && nearf(fusion.z, 0.0f, 1.0e-4f) &&
			     nearf(fusion.vz, 0.0f, 1.0e-4f));

	/* One second of 1 m/s2 upwards, on the accelerometer alone. */
	const float dt = 0.002f;
	const int32_t at_rest = (int32_t)lrintf((9.81f + bias_true) * 1000.0f);

	for (int i = 0; i < 500; i++) {
		fusion_predict(&fusion, at_rest + 1000, dt);
	}
	check_value("vertical speed after 1 m/s2 for 1 s", nearf(fusion.vz, 1.0f, 0.05f),
		    fusion.vz, "m/s", "1.00 +- 0.05 m/s");
	check_value("altitude after 1 m/s2 for 1 s", nearf(fusion.z, 0.5f, 0.05f), fusion.z, "m",
		    "0.50 +- 0.05 m");

	/* The speed goes back to 0 at 1 m; then twenty seconds at rest with a barometer that says 2 m. */
	for (int i = 0; i < 500; i++) {
		fusion_predict(&fusion, at_rest - 1000, dt);
	}
	for (int i = 0; i < 10000; i++) {
		fusion_predict(&fusion, at_rest, dt);
		if ((i % 10) == 0) {
			fusion_update_baro(&fusion, (uint32_t)lrintf((p0_true - 11.9f * 2.0f) * 16.0f));
		}
	}
	check_value("altitude after the barometer pulls it to 2 m", nearf(fusion.z, 2.0f, 0.3f),
		    fusion.z, "m", "2.0 +- 0.3 m");
	check_value("vertical speed after the barometer pulls it to 2 m",
		    nearf(fusion.vz, 0.0f, 0.1f), fusion.vz, "m/s", "0.0 +- 0.1 m/s");

	/* Fresh filter at rest for one second, a rangefinder value every 40 ms (step 1's shape). */
	float with, without;

	range_second(bias_true, p0_true, 49u, &with, &without);
	check_value("rangefinder value 49 is ignored", fabsf(with - without) <= 0.001f, with, "m",
		    "within 0.001 m of the estimate without values");
	range_second(bias_true, p0_true, 50u, &with, &without);
	check_value("rangefinder value 50 is used", range_used(with, without, 0.050f), with, "m",
		    "at least half way from the estimate without values to 0.050 m");
	range_second(bias_true, p0_true, 4000u, &with, &without);
	check_value("rangefinder value 4000 is used", range_used(with, without, 4.000f), with, "m",
		    "at least half way from the estimate without values to 4.000 m");
	range_second(bias_true, p0_true, 4001u, &with, &without);
	check_value("rangefinder value 4001 is ignored", fabsf(with - without) <= 0.001f, with, "m",
		    "within 0.001 m of the estimate without values");
	range_second(bias_true, p0_true, 0xFFFFFFFFu, &with, &without);
	check_value("rangefinder value 0xFFFFFFFF is ignored", fabsf(with - without) <= 0.001f, with,
		    "m", "within 0.001 m of the estimate without values");
}

/* Up to 6 m in seven seconds, then 20 s there: too high for the rangefinder, so the noisy barometer
 * and the noisy accelerometer are all there is. */
static void sample_fusion_high(void)
{
	const float bias_true = -0.12f;
	const float p0_true = 100400.0f;
	const float dt = 0.002f;
	fusion_state_t fusion;
	float z = 0.0f, vz = 0.0f, sum_sq = 0.0f;
	int n = 0;

	fusion_init(&fusion);
	prng_state = 0x51EDu;
	for (int i = 0; i < 500; i++) {
		fusion_calibrate_acc(&fusion, (int32_t)lrintf((9.81f + bias_true + 0.15f * prng_gauss()) * 1000.0f));
		if ((i % 10) == 0) {
			fusion_calibrate_baro(&fusion, (uint32_t)lrintf((p0_true + 4.0f * prng_gauss()) * 16.0f));
		}
	}
	fusion_finish_calibration(&fusion);
	for (int i = 0; i < 13500; i++) {
		const float t = (float)i * dt;
		const float acc = t < 1.0f ? 1.0f : t >= 6.0f && t < 7.0f ? -1.0f : 0.0f;

		vz += acc * dt;
		z += vz * dt;
		fusion_predict(&fusion, (int32_t)lrintf((9.81f + bias_true + acc + 0.15f * prng_gauss()) * 1000.0f), dt);
		if ((i % 10) == 0) {
			fusion_update_baro(&fusion,
					   (uint32_t)lrintf((p0_true - 11.9f * z + 4.0f * prng_gauss()) * 16.0f));
		}
		if (t >= 12.0f) {
			sum_sq += (fusion.z - z) * (fusion.z - z);
			n++;
		}
	}
	float rms = sqrtf(sum_sq / (float)n);

	check_value("altitude error at 6 m (RMS)", rms <= 0.10f, rms, "m", "0.10 m");
}

/* Minimal point-mass vertical plant for the steady-state disturbance and step-down checks. */
typedef struct {
	float z;
	float vz;
	float motor;
	float armed_seconds;
	float battery_v;
} sample_pm_t;

static void sample_pm_step(sample_pm_t *p, uint32_t pulse, float dt, float mass_kg,
			   int armed, float disturbance_up_n)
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
		float battery = p->battery_v - 0.012f * p->armed_seconds;
		float volume = (battery / 16.8f) * (battery / 16.8f);
		float thrust = 4.0f * 8.0f * (0.3f * p->motor + 0.7f * p->motor * p->motor) *
			       volume;
		float rel = p->vz;
		float drag = -0.25f * rel * fabsf(rel);
		float accel = (thrust + drag + disturbance_up_n) / mass_kg - 9.81f;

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

static void sample_constant_disturbance(void)
{
	control_state_t ctl;
	control_out_t out;
	sample_pm_t plant = { .battery_v = 16.8f };
	const float dt = 0.002f;
	const float setpoint = 2.0f;
	float sum_sq = 0.0f;
	int n = 0;

	control_init(&ctl);
	for (int step = 0; step < 10000; step++) {
		float t = (float)step * dt;
		int armed = (t >= 1.0f) ? 1 : 0;

		control_step(&ctl, armed, setpoint, plant.z, plant.vz, 0, 0, -0.40f, dt,
			     &out);
		sample_pm_step(&plant, out.pulse_us, dt, 1.40f, armed, 2.0f);
		if (t >= 18.0f) {
			float err = plant.z - setpoint;

			sum_sq += err * err;
			n++;
		}
	}
	float rms = (n > 0) ? sqrtf(sum_sq / (float)n) : 99.0f;

	check_value("altitude error with a constant disturbance (RMS)",
		    ctl.mode == 2 && rms < 0.02f, rms, "m", "0.020 m");
}

static float sample_step_down_sink(float mass_kg)
{
	control_state_t ctl;
	control_out_t out;
	sample_pm_t plant = { .z = 6.0f, .battery_v = 14.6f };
	const float dt = 0.002f;
	float max_sink = 0.0f;

	control_init(&ctl);
	control_begin_flight(&ctl);
	for (int step = 0; step < 13 * 500; step++) {
		float t = (float)step * dt;
		float setpoint = t < 5.0f ? 6.0f : 2.0f;

		control_step(&ctl, 1, setpoint, plant.z, plant.vz, 0, 0, -0.40f, dt, &out);
		sample_pm_step(&plant, out.pulse_us, dt, mass_kg, 1, 0.0f);
		if (t >= 5.0f && -plant.vz > max_sink) {
			max_sink = -plant.vz;
		}
	}
	return max_sink;
}

static void sample_control(void)
{
	control_state_t ctl;
	control_out_t out;
	const float dt = 0.002f;
	uint32_t pulses[10];
	int pulses_ok = 1;
	float max_rise = 0.0f;

	control_init(&ctl);
	control_step(&ctl, 0, 1.5f, 0.0f, 0.0f, 0, 0, -0.40f, dt, &out);
	check_value("disarmed pulse", out.mode == 0 && out.pulse_us == 1000u,
		    (float)out.pulse_us, "us", "1000 us");

	for (int i = 0; i < 10; i++) {
		control_step(&ctl, 1, 1.5f, 0.0f, 0.0f, 0, 0, -0.40f, dt, &out);
		pulses[i] = out.pulse_us;
		if (out.pulse_us < 1000u || out.pulse_us > 2000u) {
			pulses_ok = 0;
		}
		if (i >= 5) {
			float rise = (float)pulses[i] - (float)pulses[i - 5];

			if (rise > max_rise) {
				max_rise = rise;
			}
		}
	}
	check_value("largest pulse rise in 10 ms", pulses_ok && max_rise <= 100.0f, max_rise, "us",
		    "100 us");
	check_value("commanded vertical speed in TAKEOFF",
		    ctl.mode == 1 && out.vz_cmd > 0.0f && out.vz_cmd < 2.5f, out.vz_cmd, "m/s",
		    "0 to 2.5 m/s");

	/* Three seconds of sinking at full throttle, as in the brownout, then the error is gone. */
	for (int i = 0; i < 1500; i++) {
		control_step(&ctl, 1, 6.0f, 3.0f, -1.0f, 0, 0, -0.40f, dt, &out);
	}
	control_step(&ctl, 1, 6.0f, 6.0f, 0.0f, 0, 0, -0.40f, dt, &out);
	check_value("the throttle leaves its limit when the error is gone (no windup)",
		    out.throttle > 0.3f && out.throttle < 0.95f, out.throttle, "", "0.30 to 0.95");

	control_step(&ctl, 1, 2.0f, 2.0f, 0.0f, 1, 0, -0.40f, dt, &out);
	check_value("failsafe descent command on barometer fault",
		    out.mode == 3 && nearf(out.vz_cmd, -0.40f, 0.01f), out.vz_cmd, "m/s",
		    "-0.40 +- 0.01 m/s");

	float heavy = sample_step_down_sink(1.15f * 1.08f);
	float light = sample_step_down_sink(1.15f * 0.92f);

	check_value("largest sink speed, step down, heavy vehicle", heavy <= 1.2f, heavy, "m/s",
		    "1.2 m/s");
	check_value("largest sink speed, step down, light vehicle", light <= 1.2f, light, "m/s",
		    "1.2 m/s");
}

static void sample_health(void)
{
	health_state_t health;
	health_out_t out;
	uint32_t seq = 100u;
	uint32_t value = 123456u;
	int false_fault = 0;
	int fault_step = -1;

	health_init(&health);
	health_begin_flight(&health, seq);
	for (int i = 0; i < 250; i++) {
		seq++;
		value = 120000u + (uint32_t)(i * 7919u % 4000u);
		health_step(&health, 0, seq, value, 0.0f, 0.0f, 0.0f, 0.020f, &out);
		if (out.baro_fault) {
			false_fault = 1;
		}
	}
	check_value("stuck faults on varying barometer samples", !false_fault, (float)false_fault,
		    "faults", "0 faults");
	for (int i = 1; i <= 20; i++) {
		seq++;
		health_step(&health, 0, seq, value, 0.0f, 0.0f, 0.0f, 0.020f, &out);
		if (out.new_fault && fault_step < 0) {
			fault_step = i;
		}
	}
	check_value("stuck barometer detected within 300 ms and latched with descent command",
		    fault_step > 0 && fault_step <= 15 && out.baro_fault == 1 &&
			    out.descent_vz <= -0.2f && out.descent_vz >= -0.8f,
		    (float)(fault_step > 0 ? fault_step : 0) * 20.0f, "ms", "0 to 300 ms");

	health_init(&health);
	health_begin_flight(&health, seq);
	for (int i = 0; i < 300; i++) {
		health_step(&health, 0, seq, 120000u, 1.8f, 1.8f, -0.1f, 0.002f, &out);
	}
	check_result("missing BARO_SEQ is detected as a fault", out.baro_fault == 1);
	health_step(&health, 1, seq, 120000u, -0.02f, -0.02f, -0.4f, 0.002f, &out);
	check_result("touchdown is declared at the platform",
		     out.touchdown == 1 && out.disarm == 1);

	/* The slow barometer of the flights: every value four times, one 0.46 s pause, no fault. */
	health_init(&health);
	health_begin_flight(&health, 500u);
	prng_state = 0x5EED1u;
	seq = 500u;
	value = 120000u;
	float alt = 2.0f;
	int hold = 0, paused = 0, slow_faults = 0;

	for (int step = 0; step < 10000; step++) {
		if ((step % 10) == 0) {
			if (step == 4000 && paused == 0) {
				paused = 22;
			}
			if (paused > 0) {
				paused--;
			} else {
				seq++;
				if (hold == 0) {
					value = 120000u + (uint32_t)((step / 10) * 91u % 4000u);
					alt = 2.0f + prng_noise(0.34f);
					hold = 4;
				}
				hold--;
			}
		}
		health_step(&health, 0, seq, value, alt, 2.0f, -0.4f, 0.002f, &out);
		if (out.baro_fault) {
			slow_faults++;
		}
	}
	check_value("faults in the slow barometer with four repeats and a 0.46 s pause",
		    slow_faults == 0, (float)slow_faults, "faults", "0 faults");

	/* jump check: begin */
	for (int dir = 0; dir < 2; dir++) {
		const float shift = dir == 0 ? 1.5f : -1.5f;
		const int jump_sample = 40 * 50;
		const int jump_step = jump_sample * 10;
		int first_fault = -1;
		int early = 0;

		health_init(&health);
		health_begin_flight(&health, 700u);
		prng_state = dir == 0 ? 0x1A2B3Cu : 0x4D5E6Fu;
		seq = 700u;
		for (int step = 0; step < 60 * 500; step++) {
			if ((step % 10) == 0) {
				seq++;
				value = 125000u + (uint32_t)((step / 10) * 13u % 4000u);
				alt = 2.0f + prng_noise(0.34f) +
				      (step >= jump_step ? shift : 0.0f);
			}
			health_step(&health, 0, seq, value, alt, 2.0f, -0.4f, 0.002f, &out);
			if (out.new_fault && first_fault < 0) {
				first_fault = step;
			}
			if (step < jump_step && out.baro_fault) {
				early = 1;
			}
		}
		float delay = first_fault >= 0 ? (float)(first_fault - jump_step) * 0.002f : 99.0f;
		int ok = !early && first_fault >= jump_step && first_fault >= 0 && delay <= 0.50f &&
			 out.baro_fault == 1;

		check_value(dir == 0 ? "time from a barometer jump of 1.5 m up to the fault"
				     : "time from a barometer jump of 1.5 m down to the fault",
			    ok, delay, "s", "0 to 0.50 s");
	}
	/* jump check: end */
}

void run_sample_tests(void)
{
	sample_fusion();
	sample_fusion_high();
	sample_control();
	sample_constant_disturbance();
	sample_health();
}
