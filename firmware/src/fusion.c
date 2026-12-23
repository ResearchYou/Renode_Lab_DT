/*
 * TODO 1: altitude and vertical-speed fusion.
 * Calibrate the accelerometer bias and barometer reference while disarmed.
 * Fuse accelerometer, delayed barometer and valid rangefinder samples into the fused
 * altitude and vertical speed, keeping the barometer reference offset.
 */
#include "fusion.h"

#include <string.h>

void fusion_init(fusion_state_t *s) {
	memset(s, 0, sizeof(*s));
	s->baro_enabled = 1;
}

void fusion_calibrate_acc(fusion_state_t *s, int32_t acc_mms2) {
	(void)s;
	(void)acc_mms2;
}

void fusion_calibrate_baro(fusion_state_t *s, uint32_t baro_raw) {
	(void)s;
	(void)baro_raw;
}

void fusion_finish_calibration(fusion_state_t *s) {
	(void)s;
}

void fusion_predict(fusion_state_t *s, int32_t acc_mms2, float dt) {
	(void)s;
	(void)acc_mms2;
	(void)dt;
}

void fusion_update_baro(fusion_state_t *s, uint32_t baro_raw) {
	(void)s;
	(void)baro_raw;
}

void fusion_update_range(fusion_state_t *s, uint32_t range_mm) {
	(void)s;
	(void)range_mm;
}

void fusion_set_baro_enabled(fusion_state_t *s, int enabled) {
	s->baro_enabled = (enabled != 0) ? 1 : 0;
}