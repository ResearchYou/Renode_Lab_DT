#include "test_common.h"
#include "health.h"

static void test_stuck_baro_detector(void)
{
	health_state_t health;
	health_out_t out;
	uint32_t seq = 100u;
	uint32_t value = 123456u;
	int false_fault = 0;
	int fault_step = -1;
	int first_fault_before_stuck = 0;

	health_init(&health);
	health_begin_flight(&health, seq);

	/* 5 s of normal barometer noise (50 Hz, VARYING values). */
	for (int i = 0; i < 250; i++) {
		seq++;
		value = 120000u + (uint32_t)(i * 7919u % 4000u);
		health_step(&health, 0, seq, value, 0.0f, 0.0f, 0.020f, &out);
		if (out.baro_fault) {
			false_fault = 1;
		}
	}

	/* BARO_SEQ keeps counting while the VALUE repeats the last value. */
	int i;
	for (i = 1; i <= 20; i++) {
		seq++;
		health_step(&health, 0, seq, value, 0.0f, 0.0f, 0.020f, &out);
		if (out.new_fault && fault_step < 0) {
			fault_step = i;
		}
		if (out.new_fault && i < HEALTH_STUCK_SAMPLES) {
			first_fault_before_stuck = 1;
		}
	}
	check_eq_int("no stuck fault on varying barometer noise", false_fault, 0L);
	check_gt("stuck barometer detected while BARO_SEQ counts", fault_step, 0.0);
	check_le("stuck detection within 300 ms", fault_step, 15.0);
	check_eq_int("detector needs the repetition window", first_fault_before_stuck, 0L);
	check_eq_int("baro fault latched", out.baro_fault, 1L);
	/* Latched: normal samples after the fault do not clear it. */
	seq++;
	health_step(&health, 0, seq, value + 10u, 1.0f, -0.4f, 0.002f, &out);
	check_eq_int("fault stays latched", out.baro_fault, 1L);
}

static void test_missing_baro_and_failsafe_landing(void)
{
	health_state_t health;
	health_out_t out;
	uint32_t seq = 10u;

	health_init(&health);
	health_begin_flight(&health, seq);

	/* No barometer sequence changes for 0.6 s. */
	int saw_new_fault = 0;
	for (int i = 0; i < 300; i++) {
		health_step(&health, 0, seq, 120000u, 1.8f, -0.1f, 0.002f, &out);
		if (out.new_fault) {
			saw_new_fault = 1;
		}
	}
	char miss_detail[128];

	snprintf(miss_detail, sizeof(miss_detail),
		 "measured baro_fault %d and new_fault %d, limit 1 and 1",
		 out.baro_fault, saw_new_fault);
	check_cond_detail(out.baro_fault == 1 && saw_new_fault == 1,
			  "missing BARO_SEQ is detected as a baro fault", miss_detail);
	check_range("failsafe descent command is inside 0.2-0.8 m/s", out.descent_vz,
		    -0.8f, -0.2f);

	/* Not yet below the platform: no touchdown. */
	health_step(&health, 1, seq, 120000u, 0.5f, -0.4f, 0.002f, &out);
	check_eq_int("no touchdown at 0.5 m", out.touchdown, 0L);
	health_step(&health, 1, seq, 120000u, -0.02f, -0.4f, 0.002f, &out);
	char touch_detail[128];

	snprintf(touch_detail, sizeof(touch_detail),
		 "measured touchdown %d and disarm %d, limit 1 and 1",
		 out.touchdown, out.disarm);
	check_cond_detail(out.touchdown == 1 && out.disarm == 1,
			  "touchdown and disarm once the fused altitude reaches the platform",
			  touch_detail);
}

void run_health_tests(void)
{
	test_stuck_baro_detector();
	test_missing_baro_and_failsafe_landing();
}