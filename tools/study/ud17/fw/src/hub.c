/*
 * UnderDeck reference flight controller: hub access, the data-ready IRQ and the 500 Hz
 * control thread.  The IRQ handler only reads STATUS (to drop the level IRQ) and wakes the
 * control thread; every sensor read and every motor/MODE/LOOP write happens in the thread.
 */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

#include "control.h"
#include "fusion.h"
#include "health.h"
#include "motors.h"
#include "quad_hub.h"

extern void ud17_on_baro(float p0_pa, float baro_offset, uint32_t baro_raw, uint32_t baro_seq, float z_est, float vz_est);
extern void ud17_on_health(const health_out_t *out, float z_est, float vz_est);

static K_SEM_DEFINE(imu_sem, 0, 1);

static void hub_isr(const void *arg)
{
	ARG_UNUSED(arg);

	/* Reading STATUS clears the pending bits and drops the level IRQ line. */
	(void)quad_hub_read(QUAD_REG_STATUS);
	k_sem_give(&imu_sem);
}

int main(void)
{
	fusion_state_t fusion;
	control_state_t control;
	health_state_t health;
	uint32_t last_imu_seq = 0;
	uint32_t last_baro_seq = 0;
	uint32_t last_range_seq = 0;
	int flight = 0;
	uint32_t last_print_ms = 0;

	fusion_init(&fusion);
	control_init(&control);
	health_init(&health);

	IRQ_CONNECT(QUAD_HUB_IRQ_LINE, 0, hub_isr, NULL, 0);
	irq_enable(QUAD_HUB_IRQ_LINE);
	quad_hub_write(QUAD_REG_MODE, QUAD_MODE_DISARMED);

	printk("underdeck fc: hub id=%#x\n", quad_hub_read(QUAD_REG_ID));

	while (true) {
		k_sem_take(&imu_sem, K_FOREVER);

		const uint32_t imu_seq = quad_hub_read(QUAD_REG_IMU_SEQ);
		if (imu_seq == last_imu_seq) {
			continue;
		}
		last_imu_seq = imu_seq;

		const int32_t acc_raw = (int32_t)quad_hub_read(QUAD_REG_ACC_Z);
		const uint32_t baro_seq = quad_hub_read(QUAD_REG_BARO_SEQ);
		const uint32_t baro_raw = quad_hub_read(QUAD_REG_BARO_P);
		const uint32_t range_seq = quad_hub_read(QUAD_REG_RANGE_SEQ);
		const uint32_t range_raw = quad_hub_read(QUAD_REG_RANGE_MM);
		const int armed = quad_hub_read(QUAD_REG_RC_ARM) != 0u;
		const uint32_t sp_mm = quad_hub_read(QUAD_REG_RC_ALT_MM);
		const float dt = QUAD_IMU_DT_S;

		if (!armed) {
			/* Platform calibration: accelerometer bias and barometer reference. */
			fusion_calibrate_acc(&fusion, acc_raw);
			if (baro_seq != last_baro_seq) {
				last_baro_seq = baro_seq;
				fusion_calibrate_baro(&fusion, baro_raw);
			}
			last_range_seq = range_seq;
			if (flight) {
				control_out_t cout;
				control_step(&control, 0, 0.0f, 0.0f, 0.0f, 0, 0, 0.0f, dt,
					     &cout);
				if (cout.mode_changed) {
					quad_hub_write(QUAD_REG_MODE, (uint32_t)cout.mode);
				}
				flight = 0;
			} else if (control.mode != QUAD_MODE_DISARMED) {
				quad_hub_write(QUAD_REG_MODE, QUAD_MODE_DISARMED);
				control.mode = QUAD_MODE_DISARMED;
			}
			motors_set_pulse(1000u);
			quad_hub_write(QUAD_REG_LOOP, imu_seq);
			continue;
		}

		if (!flight) {
			fusion_finish_calibration(&fusion);
			health_begin_flight(&health, baro_seq);
			control_begin_flight(&control);
			flight = 1;
		}

		fusion_predict(&fusion, acc_raw, dt);
		if (baro_seq != last_baro_seq) {
			last_baro_seq = baro_seq;
			ud17_on_baro(fusion.p0_pa, fusion.baro_offset, baro_raw, baro_seq, fusion.z, fusion.vz);
			fusion_update_baro(&fusion, baro_raw);
		}
		if (range_seq != last_range_seq) {
			last_range_seq = range_seq;
			fusion_update_range(&fusion, range_raw);
		}

		health_out_t hout;
		const int in_failsafe = (control.mode == QUAD_MODE_FAILSAFE);
		health_step(&health, in_failsafe, baro_seq, baro_raw, fusion.z, fusion.vz, dt,
			    &hout);
		ud17_on_health(&hout, fusion.z, fusion.vz);
		if (hout.new_fault) {
			fusion_set_baro_enabled(&fusion, 0);
		}

		control_out_t cout;
		control_step(&control, 1, (float)sp_mm * 0.001f, fusion.z, fusion.vz,
			     hout.baro_fault, hout.touchdown, hout.descent_vz, dt, &cout);
		if (cout.mode_changed) {
			quad_hub_write(QUAD_REG_MODE, (uint32_t)cout.mode);
		}
		motors_set_pulse(cout.pulse_us);
		quad_hub_write(QUAD_REG_LOOP, imu_seq);

		const uint32_t now_ms = k_uptime_get_32();
		if (now_ms - last_print_ms >= 1000u) {
			last_print_ms = now_ms;
			printk("fc t=%u z=%d cm vz=%d cm/s mode=%d\n", now_ms,
			       (int)(fusion.z * 100.0f), (int)(fusion.vz * 100.0f),
			       cout.mode);
		}
	}
	return 0;
}