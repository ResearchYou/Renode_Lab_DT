/*
 * TODO: altitude and vertical-speed fusion.
 * Calibrate the accelerometer bias and barometer reference while disarmed.
 * Fuse accelerometer, delayed barometer and valid rangefinder samples into the fused
 * altitude and vertical speed, keeping the barometer reference offset.
 */
#include "fusion.h"

#include <math.h>
#include <string.h>

void fusion_init(fusion_state_t *s) {
	memset(s, 0, sizeof(*s));
	s->baro_enabled = 1;
	s->range_recent_s = 10.0f;
}

void fusion_calibrate_acc(fusion_state_t *s, int32_t acc_mms2) {
	s->acc_calib_sum += (double)acc_mms2 * 0.001;
	s->acc_calib_n++;
}

void fusion_calibrate_baro(fusion_state_t *s, uint32_t baro_raw) {
	s->baro_calib_sum += (double)baro_raw * 0.0625;
	s->baro_calib_n++;
}

void fusion_finish_calibration(fusion_state_t *s) {
	if (s->acc_calib_n > 0) {
		s->bias_ms2 = (float)(s->acc_calib_sum / s->acc_calib_n) - 9.81f;
	}
	if (s->baro_calib_n > 0) {
		s->p0_pa = (float)(s->baro_calib_sum / s->baro_calib_n);
	}
	s->z = 0.0f;
	s->vz = 0.0f;
	s->p00 = s->p01 = s->p11 = 0.0f;
	s->range_recent_s = 10.0f;
	s->calibrated = 1;
}

void fusion_predict(fusion_state_t *s, int32_t acc_mms2, float dt) {
	float acc = (float)acc_mms2 * 0.001f;
	float a = 0.0f;
	if (fabsf(acc) <= 25.0f) {
		a = acc - 9.81f - s->bias_ms2;
	}
	const float dt2 = dt * dt;
	s->z += s->vz * dt + 0.5f * a * dt2;
	s->vz += a * dt;
	const float qa = 0.25f;
	const float p00 = s->p00 + 2.0f * dt * s->p01 + dt2 * s->p11 + qa * dt2 * dt2 * 0.25f;
	const float p01 = s->p01 + dt * s->p11 + qa * dt2 * dt * 0.5f;
	const float p11 = s->p11 + qa * dt2;
	s->p00 = p00;
	s->p01 = p01;
	s->p11 = p11;
	s->range_recent_s += dt;
}

static void kalman_correct(fusion_state_t *s, float meas, float r) {
	const float p00 = s->p00;
	const float p01 = s->p01;
	const float p11 = s->p11;
	const float resid = meas - s->z;
	const float scov = p00 + r;
	const float k0 = p00 / scov;
	const float k1 = p01 / scov;
	s->z += k0 * resid;
	s->vz += k1 * resid;
	s->p00 = p00 - k0 * p00;
	s->p01 = p01 - k0 * p01;
	s->p11 = p11 - k1 * p01;
}

void fusion_update_baro(fusion_state_t *s, uint32_t baro_raw) {
	if (!s->baro_enabled) {
		return;
	}
	const float p_pa = (float)baro_raw * 0.0625f;
	const float baro_alt = (s->p0_pa - p_pa) / 11.9f;
	if (s->range_recent_s <= 0.06f) {
		s->baro_offset += 0.02f * ((baro_alt - s->z) - s->baro_offset);
	}
	kalman_correct(s, baro_alt - s->baro_offset, 0.12f);
	s->baro_updates++;
}

void fusion_update_range(fusion_state_t *s, uint32_t range_mm) {
	if (range_mm < 50u || range_mm > 4000u) {
		return;
	}
	s->range_recent_s = 0.0f;
	kalman_correct(s, (float)range_mm * 0.001f, 0.0001f);
	s->range_updates++;
}

void fusion_set_baro_enabled(fusion_state_t *s, int enabled) {
	s->baro_enabled = (enabled != 0) ? 1 : 0;
}
