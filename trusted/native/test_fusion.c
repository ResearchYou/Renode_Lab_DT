#include "test_common.h"
#include "fusion.h"

#include <math.h>
#include <stdint.h>

/* Deterministic pseudo-noise for the synthetic trace. */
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

static int32_t encode_baro(float p_pa)
{
	float v = p_pa * 16.0f;

	if (v < 0.0f) {
		return 0;
	}
	return (int32_t)(v + 0.5f);
}

static float true_altitude(float t)
{
	if (t < 1.0f) {
		return 0.0f;
	}
	if (t < 4.0f) {
		float u = (t - 1.0f) / 3.0f;

		return 1.5f * (u * u * (3.0f - 2.0f * u));
	}
	if (t < 8.0f) {
		return 1.5f;
	}
	if (t < 12.0f) {
		float u = (t - 8.0f) / 4.0f;

		return 1.5f + 4.5f * (u * u * (3.0f - 2.0f * u));
	}
	return 6.0f;
}

static void test_synthetic_trace(void)
{
	const float dt = 0.002f;
	const float bias_true = 0.18f;
	const float p0_true = 101325.0f;
	const float grav = 9.81f;
	fusion_state_t fusion;
	float acc_noise = 0.15f;
	float baro_noise = 4.0f;
	float range_noise = 0.010f;

	fusion_init(&fusion);
	prng_state = 0xA5A5u;

	/* 1 s on the platform: the plant's accelerometer is quiet before ARM, the barometer is not. */
	for (int i = 0; i < 500; i++) {
		float acc = (grav + bias_true) * 1000.0f;
		float baro = (p0_true + baro_noise * prng_gauss()) * 16.0f;

		fusion_calibrate_acc(&fusion, (int32_t)lrintf(acc));
		if ((i % 10) == 0) {
			fusion_calibrate_baro(&fusion, (uint32_t)encode_baro(baro / 16.0f));
		}
	}
	fusion_finish_calibration(&fusion);
	check_near("bias estimate near truth", fusion.bias_ms2, bias_true, 0.005f);
	check_near("baro reference near truth", fusion.p0_pa, p0_true, 2.0f);
	char rest_detail[128];

	snprintf(rest_detail, sizeof(rest_detail),
		 "measured z %.6g and vz %.6g, limit +-0.0001 and +-0.0001",
		 (double)fusion.z, (double)fusion.vz);
	check_cond_detail(fabsf(fusion.z) <= 1.0e-4f && fabsf(fusion.vz) <= 1.0e-4f,
			  "flight state starts at rest on the platform", rest_detail);

	/* 16 s synthetic flight with delayed barometer and rangefinder near the water. */
	float sum_sq_low = 0.0f;
	float sum_sq_high = 0.0f;
	int n_low = 0;
	int n_high = 0;
	float prev_z[16] = { 0 };

	for (int step = 1; step <= 8000; step++) {
		float t = (float)step * dt;
		float z = true_altitude(t);
		float z_delay = (step > 10) ? prev_z[(step - 10) % 16] : 0.0f;
		float vz = (true_altitude(t + 0.001f) - true_altitude(t - 0.001f)) / 0.002f;
		/* Specific force = a + g, plus bias and accelerometer noise. */
		float az = (true_altitude(t + 0.001f) - 2.0f * z +
			    true_altitude(t - 0.001f)) / (0.001f * 0.001f);
		float acc = (az + grav + bias_true + acc_noise * prng_gauss()) * 1000.0f;

		fusion_predict(&fusion, (int32_t)lrintf(acc), dt);
		if ((step % 10) == 0) {
			float baro = p0_true - 11.9f * z_delay + baro_noise * prng_gauss();

			fusion_update_baro(&fusion, (uint32_t)encode_baro(baro));
		}
		if ((step % 20) == 0) {
			float range_m = z + range_noise * prng_gauss();

			if (range_m >= 0.05f && range_m <= 4.0f) {
				fusion_update_range(&fusion, (uint32_t)lrintf(range_m * 1000.0f));
			} else {
				fusion_update_range(&fusion, 0xFFFFFFFFu);
			}
		}
		prev_z[step % 16] = z;

		float err = fusion.z - z;

		if (z < 4.0f && z > 0.2f) {
			sum_sq_low += err * err;
			n_low++;
		}
		if (z > 5.5f && t > 12.5f) {
			sum_sq_high += err * err;
			n_high++;
		}
		(void)vz;
	}
	float rms_low = (n_low > 0) ? sqrtf(sum_sq_low / (float)n_low) : 99.0f;
	float rms_high = (n_high > 0) ? sqrtf(sum_sq_high / (float)n_high) : 99.0f;

	check_lt("rangefinder-blended altitude RMS below 5 cm", rms_low, 0.05f);
	check_lt("barometer-only altitude RMS below 10 cm", rms_high, 0.10f);
}

static void test_baro_fault_uses_accel_and_range(void)
{
	const float dt = 0.002f;
	const float bias_true = -0.22f;
	const float p0_true = 100200.0f;
	fusion_state_t fusion;

	fusion_init(&fusion);
	prng_state = 0x5A5Au;
	for (int i = 0; i < 500; i++) {
		float acc = (9.81f + bias_true + 0.15f * prng_gauss()) * 1000.0f;

		fusion_calibrate_acc(&fusion, (int32_t)lrintf(acc));
		if ((i % 10) == 0) {
			fusion_calibrate_baro(&fusion,
					      (uint32_t)encode_baro(p0_true + 4.0f * prng_gauss()));
		}
	}
	fusion_finish_calibration(&fusion);

	/* Settle at 2 m, then descend to 0 m at 0.4 m/s on accelerometer + range only. */
	fusion_set_baro_enabled(&fusion, 0);
	float t = -3.0f;
	float max_err = 0.0f;
	int sample_i = 0;

	while (t < 4.9f) {
		float z;
		float a_true;

		if (t < 0.0f) {
			z = 2.0f;
			a_true = 0.0f;
		} else {
			float tau = 0.25f;
			float decay = expf(-t / tau);

			z = 2.0f - 0.4f * (t - tau * (1.0f - decay));
			a_true = -0.4f / tau * decay;
		}
		float acc = (a_true + 9.81f + bias_true + 0.15f * prng_gauss()) * 1000.0f;

		fusion_predict(&fusion, (int32_t)lrintf(acc), dt);
		if ((sample_i % 20) == 0) {
			float range_m = z + 0.010f * prng_gauss();

			if (range_m >= 0.05f) {
				fusion_update_range(&fusion, (uint32_t)lrintf(range_m * 1000.0f));
			}
		}
		sample_i++;
		t += dt;
		if (t > 0.5f && z > 0.10f) {
			float err = fabsf(fusion.z - z);

			if (err > max_err) {
				max_err = err;
			}
		}
	}
	check_lt("accel + range failsafe descent estimate accurate", max_err, 0.06f);
	check_eq_int("barometer disabled after the fault", (long)fusion.baro_updates, 0L);
}

void run_fusion_tests(void)
{
	test_synthetic_trace();
	test_baro_fault_uses_accel_and_range();
}