/*
 * Altitude and vertical-speed fusion (pure C, no Zephyr or register access).
 *
 * Two-state Kalman filter over [z, vz]:
 *   - accelerometer specific force drives the prediction (bias calibrated during the
 *     first second on the platform),
 *   - barometer pressure gives a delayed altitude measurement (20 ms, SPEC section 4),
 *   - the rangefinder is blended whenever it is valid near the water, and while it is
 *     valid the barometer's ground-reference error is learned in `baro_offset`.  The
 *     offset is frozen when the rangefinder leaves range so the high-altitude hold does
 *     not let barometer noise drift the altitude estimate.
 */
#ifndef QUAD_FUSION_H
#define QUAD_FUSION_H

#include <stdint.h>

#define FUSION_HIST_LEN 32
#define FUSION_BARO_DELAY_STEPS 10 /* 20 ms at 500 Hz */

typedef struct {
	int calibrated;
	uint32_t acc_calib_n;
	uint32_t baro_calib_n;
	double acc_calib_sum;
	double baro_calib_sum;

	float bias_ms2;
	float p0_pa;

	float z;
	float vz;
	float baro_offset; /* metres: baro_alt - baro_offset = true z; average many pairs,
			      one pair keeps its own noise (0.34 m) for the whole flight */

	/* Symmetric 2x2 covariance [z, vz]. */
	float p00, p01, p11;

	float z_hist[FUSION_HIST_LEN];
	int hist_idx;
	float range_recent_s;

	int baro_enabled;
	uint32_t baro_updates;
	uint32_t range_updates;
} fusion_state_t;

void fusion_init(fusion_state_t *s);
void fusion_calibrate_acc(fusion_state_t *s, int32_t acc_mms2);
void fusion_calibrate_baro(fusion_state_t *s, uint32_t baro_raw);
void fusion_finish_calibration(fusion_state_t *s);

void fusion_predict(fusion_state_t *s, int32_t acc_mms2, float dt);
void fusion_update_baro(fusion_state_t *s, uint32_t baro_raw);
void fusion_update_range(fusion_state_t *s, uint32_t range_mm);
void fusion_set_baro_enabled(fusion_state_t *s, int enabled);

#endif /* QUAD_FUSION_H */