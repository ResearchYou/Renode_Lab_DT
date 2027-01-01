/* Small sample host suite (16 checks).  The graded suite is the trusted host suite; this one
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
	check_result("accelerometer bias estimate near truth",
		     nearf(fusion.bias_ms2, bias_true, 0.01f));
	check_result("barometer reference near truth", nearf(fusion.p0_pa, p0_true, 3.0f));
	check_result("calibration completes at rest on the platform",
		     fusion.calibrated && nearf(fusion.z, 0.0f, 1.0e-4f) &&
			     nearf(fusion.vz, 0.0f, 1.0e-4f));

	/* One second of 1 m/s2 upwards, on the accelerometer alone. */
	const float dt = 0.002f;
	const int32_t at_rest = (int32_t)lrintf((9.81f + bias_true) * 1000.0f);

	for (int i = 0; i < 500; i++) {
		fusion_predict(&fusion, at_rest + 1000, dt);
	}
	check_result("prediction: 1 m/s2 for 1 s gives 1 m/s and 0.5 m",
		     nearf(fusion.vz, 1.0f, 0.05f) && nearf(fusion.z, 0.5f, 0.05f));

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
	check_result("the barometer pulls the estimate to its altitude",
		     nearf(fusion.z, 2.0f, 0.3f) && nearf(fusion.vz, 0.0f, 0.1f));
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
	check_result("altitude error at 6 m on the noisy barometer is at most 0.10 m (RMS)",
		     sqrtf(sum_sq / (float)n) <= 0.10f);
}

/* Minimal point-mass vertical plant for the steady-state disturbance check. */
typedef struct {
	float z;
	float vz;
	float motor;
	float armed_seconds;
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
		float battery = 16.8f - 0.012f * p->armed_seconds;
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
	sample_pm_t plant = { 0 };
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

	check_result("altitude error goes to zero with a constant disturbance",
		     ctl.mode == 2 && rms < 0.02f);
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
	check_result("disarmed output is 1000 us in DISARMED",
		     out.mode == 0 && out.pulse_us == 1000u);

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
	check_result("pulses stay in range and rise at most 100 us per 10 ms",
		     pulses_ok && max_rise <= 100.0f);
	check_result("controller enters TAKEOFF and commands a climb below 2.5 m/s",
		     ctl.mode == 1 && out.vz_cmd > 0.0f && out.vz_cmd < 2.5f);

	/* Three seconds of sinking at full throttle, as in the brownout, then the error is gone. */
	for (int i = 0; i < 1500; i++) {
		control_step(&ctl, 1, 6.0f, 3.0f, -1.0f, 0, 0, -0.40f, dt, &out);
	}
	control_step(&ctl, 1, 6.0f, 6.0f, 0.0f, 0, 0, -0.40f, dt, &out);
	check_result("the throttle leaves its limit when the error is gone (no windup)",
		     out.throttle > 0.3f && out.throttle < 0.95f);

	control_step(&ctl, 1, 2.0f, 2.0f, 0.0f, 1, 0, -0.40f, dt, &out);
	check_result("barometer fault enters FAILSAFE_LAND with the descent command",
		     out.mode == 3 && nearf(out.vz_cmd, -0.40f, 0.01f));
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
	check_result("no stuck fault on varying barometer samples", !false_fault);
	for (int i = 1; i <= 20; i++) {
		seq++;
		health_step(&health, 0, seq, value, 0.0f, 0.0f, 0.0f, 0.020f, &out);
		if (out.new_fault && fault_step < 0) {
			fault_step = i;
		}
	}
	check_result("stuck barometer detected within 300 ms and latched with descent command",
		     fault_step > 0 && fault_step <= 15 && out.baro_fault == 1 &&
			     out.descent_vz <= -0.2f && out.descent_vz >= -0.8f);

	health_init(&health);
	health_begin_flight(&health, seq);
	for (int i = 0; i < 300; i++) {
		health_step(&health, 0, seq, 120000u, 1.8f, 1.8f, -0.1f, 0.002f, &out);
	}
	check_result("missing BARO_SEQ is detected as a fault", out.baro_fault == 1);
	health_step(&health, 1, seq, 120000u, -0.02f, -0.02f, -0.4f, 0.002f, &out);
	check_result("touchdown is declared at the platform",
		     out.touchdown == 1 && out.disarm == 1);
}

void run_sample_tests(void)
{
	sample_fusion();
	sample_fusion_high();
	sample_control();
	sample_constant_disturbance();
	sample_health();
}
