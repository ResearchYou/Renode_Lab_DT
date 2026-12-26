/* Simple complementary-filter fixture (test fixture, not a mutant).
 * Fixed-gain alpha-beta blend of accelerometer prediction with barometer and
 * rangefinder measurements; barometer ground offset learned only during the
 * first valid rangefinder window and frozen afterwards. */
#include "fusion.h"

#include <math.h>
#include <string.h>

#define GRAVITY_MS2 9.81f
#define PA_PER_M 11.9f
#ifndef SIMPLE_KZ_BARO
#define SIMPLE_KZ_BARO 0.020f
#endif
#ifndef SIMPLE_KV_BARO
#define SIMPLE_KV_BARO 0.001f
#endif
#ifndef SIMPLE_KZ_RANGE
#define SIMPLE_KZ_RANGE 0.25f
#endif
#ifndef SIMPLE_KV_RANGE
#define SIMPLE_KV_RANGE 0.10f
#endif
#define RANGE_RECENT_WINDOW_S 0.06f

static double offset_sum;
static uint32_t offset_n;
static int offset_frozen;

void fusion_init(fusion_state_t *s)
{
	memset(s, 0, sizeof(*s));
	offset_sum = 0.0;
	offset_n = 0u;
	offset_frozen = 0;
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
	offset_sum = 0.0;
	offset_n = 0u;
	offset_frozen = 0;
	s->range_recent_s = 1.0f;
	s->baro_updates = 0u;
	s->range_updates = 0u;
	s->calibrated = 1;
}

void fusion_set_baro_enabled(fusion_state_t *s, int enabled)
{
	s->baro_enabled = enabled ? 1 : 0;
}

void fusion_predict(fusion_state_t *s, int32_t acc_mms2, float dt)
{
	if (!s->calibrated) {
		return;
	}
	float a = (float)acc_mms2 * 0.001f - GRAVITY_MS2 - s->bias_ms2;
	if (a > 25.0f || a < -25.0f) {
		a = 0.0f;
	}
	s->z += s->vz * dt + 0.5f * a * dt * dt;
	s->vz += a * dt;
	s->range_recent_s += dt;
}

void fusion_update_baro(fusion_state_t *s, uint32_t baro_raw)
{
	if (!s->calibrated || !s->baro_enabled) {
		return;
	}
	const float baro_alt = (s->p0_pa - (float)baro_raw * 0.0625f) / PA_PER_M;
	if (s->range_recent_s <= RANGE_RECENT_WINDOW_S) {
		if (!offset_frozen) {
			offset_sum += (double)(baro_alt - s->z);
			offset_n++;
			s->baro_offset = (float)(offset_sum / (double)offset_n);
		}
	} else if (offset_n > 0u && s->range_recent_s > 0.2f) {
		offset_frozen = 1;
	}
	const float innov = baro_alt - s->baro_offset - s->z;
	s->z += SIMPLE_KZ_BARO * innov;
	s->vz += SIMPLE_KV_BARO * innov;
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
	const float innov = z_meas - s->z;
	s->z += SIMPLE_KZ_RANGE * innov;
	s->vz += SIMPLE_KV_RANGE * innov;
	s->range_recent_s = 0.0f;
	s->range_updates++;
}
