/*
 * Barometer health, failsafe descent, touchdown detection and disarm (pure C).
 *
 * A stuck barometer is detected from the VALUE repeating while BARO_SEQ keeps counting
 * (the sensor's sequence counter alone is not trusted); a missing barometer is detected
 * when BARO_SEQ stops advancing.  Once failed, the descent is flown on the fused
 * accelerometer + rangefinder estimate (the caller has baro disabled in fusion), and
 * touchdown is declared when that estimate crosses the water platform.
 */
#ifndef QUAD_HEALTH_H
#define QUAD_HEALTH_H

#include <stdint.h>

#define HEALTH_STUCK_SAMPLES 4      /* A, A, A, A is harmless, A, A, A, A, A is a fault */
#define HEALTH_MISSING_TIMEOUT_S 0.50f
#define HEALTH_FAILSAFE_DESCENT_VZ (-0.40f) /* m/s, inside the 0.2..0.8 m/s band */
#define HEALTH_TOUCHDOWN_Z_M (-0.015f)

typedef struct {
	int have_baro;
	uint32_t last_baro_seq;
	uint32_t last_baro_p;
	int same_count;
	float since_baro_s;

	int baro_fault;
	int touchdown;

	float r[32]; /* room for what you want to remember of the barometer; the hub does not use these three */
	int r_count;
	float r_sum;
} health_state_t;

typedef struct {
	int new_baro_sample;
	int new_fault;      /* set on the step the fault is first detected */
	int baro_fault;     /* latched */
	int touchdown;      /* latched */
	int disarm;         /* set when landed; pulses must go to 1000 */
	float descent_vz;   /* commanded vertical speed while in failsafe */
} health_out_t;

void health_init(health_state_t *s);
void health_begin_flight(health_state_t *s, uint32_t baro_seq);

/*
 * Call once per IMU control step while armed.  in_failsafe is 1 once the controller has
 * entered FAILSAFE_LAND.  z_est/vz_est are the fused altitude and vertical speed (metres,
 * metres/second, up positive) with the barometer already excluded after a fault.  baro_alt is
 * the altitude (metres) that the pressure baro_p stands for, offset at arming taken off.
 */
void health_step(health_state_t *s, int in_failsafe, uint32_t baro_seq, uint32_t baro_p,
		 float baro_alt, float z_est, float vz_est, float dt, health_out_t *out);

#endif /* QUAD_HEALTH_H */
