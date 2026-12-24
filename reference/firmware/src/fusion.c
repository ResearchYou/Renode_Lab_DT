/*
 * Altitude / vertical-speed fusion.  Pure C: no Zephyr or register access.
 */
#include "fusion.h"

#include <math.h>
#include <string.h>

#define GRAVITY_MS2 9.81f
#define PA_PER_M 11.9f
#ifndef ACC_SIGMA_MS2
#define ACC_SIGMA_MS2 0.18f   /* accelerometer noise + discretisation margin */
#endif
#ifndef BARO_R_M2
#define BARO_R_M2 0.1156f     /* (4 Pa / 11.9 Pa/m)^2 ~= (0.336 m)^2 */
#endif
#ifndef RANGE_R_M2
#define RANGE_R_M2 0.000225f  /* (15 mm)^2 */
#endif
#ifndef BARO_OFFSET_WINDOW_SAMPLES
#define BARO_OFFSET_WINDOW_SAMPLES 500u /* 10 s at 50 Hz: frozen offset noise ~1 cm */
#endif
#define INIT_Z_VAR (0.01f * 0.01f)
#define INIT_VZ_VAR (0.01f * 0.01f)
#define RANGE_RECENT_WINDOW_S 0.06f /* one 40 ms range period plus margin */

/* The fixed fusion_state_t has no field for the barometer-offset window average,
 * so it keeps its own running sum/count here (one fusion filter per flight). */
static double baro_offset_sum;
static uint32_t baro_offset_n;

void fusion_init(fusion_state_t *s)
{
	memset(s, 0, sizeof(*s));
	baro_offset_sum = 0.0;
	baro_offset_n = 0u;
	s->baro_enabled = 1;
}

void fusion_calibrate_acc(fusion_state_t *s, int32_t acc_mms2)
{
	if (s->acc_calib_n < 100000u) {
		s->acc_calib_sum += (double)acc_mms2;
		s->acc_calib_n++;
	}
}

void fusion_calibrate_baro(fusion_state_t *s, uint32_t baro_raw)
{
	/* Accumulate in double so a 1 s pressure average keeps sub-pascal precision. */
	if (baro_raw != 0u && s->baro_calib_n < 100000u) {
		s->baro_calib_sum += (double)baro_raw * 0.0625;
		s->baro_calib_n++;
	}
}

void fusion_finish_calibration(fusion_state_t *s)
{
	if (s->acc_calib_n > 0u) {
		double mean_mms2 = s->acc_calib_sum / (double)s->acc_calib_n;

		s->bias_ms2 = (float)(mean_mms2 * 0.001) - GRAVITY_MS2;
	} else {
		s->bias_ms2 = 0.0f;
	}
	if (s->baro_calib_n > 0u) {
		s->p0_pa = (float)(s->baro_calib_sum / (double)s->baro_calib_n);
	} else {
		s->p0_pa = 101325.0f;
	}

	s->z = 0.0f;
	s->vz = 0.0f;
	s->baro_offset = 0.0f;
	s->p00 = INIT_Z_VAR;
	s->p01 = 0.0f;
	s->p11 = INIT_VZ_VAR;
	for (int i = 0; i < FUSION_HIST_LEN; i++) {
		s->z_hist[i] = 0.0f;
	}
	s->hist_idx = 0;
	s->range_recent_s = 1.0f;
	s->baro_updates = 0u;
	s->range_updates = 0u;
	baro_offset_sum = 0.0;
	baro_offset_n = 0u;
	s->calibrated = 1;
}

void fusion_set_baro_enabled(fusion_state_t *s, int enabled)
{
	s->baro_enabled = enabled ? 1 : 0;
}

static void fusion_push_history(fusion_state_t *s)
{
	s->z_hist[s->hist_idx] = s->z;
	s->hist_idx = (s->hist_idx + 1) % FUSION_HIST_LEN;
}

void fusion_predict(fusion_state_t *s, int32_t acc_mms2, float dt)
{
	if (!s->calibrated) {
		return;
	}
	float a = (float)acc_mms2 * 0.001f - GRAVITY_MS2 - s->bias_ms2;
	const float dt2 = dt * dt;

	/* A touchdown normal-force spike (or any impossible sample) is ignored for one step. */
	if (a > 25.0f || a < -25.0f) {
		a = 0.0f;
	}

	s->z += s->vz * dt + 0.5f * a * dt2;
	s->vz += a * dt;

	const float q = ACC_SIGMA_MS2 * ACC_SIGMA_MS2;
	const float qzz = q * 0.25f * dt2 * dt2;
	const float qzv = q * 0.5f * dt * dt2;
	const float qvv = q * dt2;
	const float p00 = s->p00 + 2.0f * dt * s->p01 + dt2 * s->p11 + qzz;
	const float p01 = s->p01 + dt * s->p11 + qzv;
	const float p11 = s->p11 + qvv;

	s->p00 = p00;
	s->p01 = p01;
	s->p11 = p11;
	s->range_recent_s += dt;
	fusion_push_history(s);
}

static void fusion_update_position(fusion_state_t *s, float measured_z, float r)
{
	const float ph0 = s->p00;
	const float ph1 = s->p01;
	const float s_term = ph0 + r;

	if (s_term <= 1.0e-12f) {
		return;
	}
	const float innov = measured_z - s->z;
	const float k0 = ph0 / s_term;
	const float k1 = ph1 / s_term;

	s->z += k0 * innov;
	s->vz += k1 * innov;
	s->p00 -= k0 * ph0;
	s->p01 -= k0 * ph1;
	s->p11 -= k1 * ph1;
	if (s->p00 < 1.0e-9f) {
		s->p00 = 1.0e-9f;
	}
	if (s->p11 < 1.0e-9f) {
		s->p11 = 1.0e-9f;
	}
}

void fusion_update_baro(fusion_state_t *s, uint32_t baro_raw)
{
	if (!s->calibrated || !s->baro_enabled) {
		return;
	}
	const float baro_alt = (s->p0_pa - (float)baro_raw * 0.0625f) / PA_PER_M;
	/* The plant's barometer reads z(t - 20 ms).  Compare against the stored delayed z. */
	const int delayed_idx =
		(s->hist_idx - 1 - FUSION_BARO_DELAY_STEPS + 2 * FUSION_HIST_LEN) % FUSION_HIST_LEN;
	const float delayed_z = s->z_hist[delayed_idx];

	if (s->range_recent_s <= RANGE_RECENT_WINDOW_S) {
		/* Learn the barometer reference error while the rangefinder pins the altitude.
		 * A 500-sample (10 s) average keeps the frozen offset's barometer noise near 1 cm. */
		baro_offset_sum += (double)baro_alt - (double)delayed_z;
		baro_offset_n++;
		if (baro_offset_n > BARO_OFFSET_WINDOW_SAMPLES) {
			baro_offset_sum *= (double)BARO_OFFSET_WINDOW_SAMPLES /
					   ((double)BARO_OFFSET_WINDOW_SAMPLES + 1.0);
			baro_offset_n = BARO_OFFSET_WINDOW_SAMPLES;
		}
		s->baro_offset = (float)(baro_offset_sum / (double)baro_offset_n);
	}

	/* Position-only measurement, corrected for the delayed measurement time. */
	const float corrected = baro_alt - s->baro_offset;
	const float offset_innov = corrected - delayed_z;
	const float ph0 = s->p00;
	const float ph1 = s->p01;
	const float s_term = ph0 + BARO_R_M2;

	if (s_term > 1.0e-12f) {
		const float k0 = ph0 / s_term;
		const float k1 = ph1 / s_term;

		s->z += k0 * offset_innov;
		s->vz += k1 * offset_innov;
		s->p00 -= k0 * ph0;
		s->p01 -= k0 * ph1;
		s->p11 -= k1 * ph1;
		if (s->p00 < 1.0e-9f) {
			s->p00 = 1.0e-9f;
		}
		if (s->p11 < 1.0e-9f) {
			s->p11 = 1.0e-9f;
		}
	}
	s->baro_updates++;
}

void fusion_update_range(fusion_state_t *s, uint32_t range_mm)
{
	if (!s->calibrated) {
		return;
	}
	if (range_mm == 0xFFFFFFFFu || range_mm < 50u || range_mm > 4000u) {
		return;
	}
	const float z_meas = (float)range_mm * 0.001f;

	fusion_update_position(s, z_meas, RANGE_R_M2);
	s->range_recent_s = 0.0f;
	s->range_updates++;
}