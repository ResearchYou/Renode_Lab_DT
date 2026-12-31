/* SlideStage sample host suite: known answers for the pure functions of ss.h (SPEC section 7).
 * The grader's suite asks the same functions with other values.
 * Build and run with firmware/tests/run.sh [FILE.c] [cc arguments].
 */
#include "ss.h"

#include <stdio.h>

static int passed, failed;

static void result(const char *name, int ok, const char *text, long long got)
{
	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: expected %s, got %lld\n", name, text, got);
	}
}

static void shape_case(const char *name, uint32_t total, uint32_t v0, uint32_t vmax,
		       uint32_t a, uint32_t up, uint32_t cr, uint32_t dn, uint32_t vp, int judge_vp)
{
	struct ss_shape sh = { 0, 0, 0, 0 };
	int ok;

	ss_move_shape(total, v0, vmax, a, &sh);
	ok = sh.n_up == up && sh.n_cruise == cr && sh.n_down == dn
	     && (!judge_vp || (sh.v_peak + 1 >= vp && sh.v_peak <= vp + 1));

	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: expected %u/%u/%u v_peak %u (1 either way), got %u/%u/%u v_peak %u\n",
		       name, up, cr, dn, vp, sh.n_up, sh.n_cruise, sh.n_down, sh.v_peak);
	}
}

/* an interval may be rounded either way and to the timer's tick: 10 us */
static int near(uint32_t got, uint32_t want)
{
	return got + 10 >= want && got <= want + 10;
}

int main(void)
{
	result("um_to_steps_10", ss_um_to_steps(10) == 1, "1", ss_um_to_steps(10));
	result("um_to_steps_15", ss_um_to_steps(15) == 1, "1", ss_um_to_steps(15));
	result("um_to_steps_21", ss_um_to_steps(21) == 2, "2", ss_um_to_steps(21));
	result("um_to_steps_m10", ss_um_to_steps(-10) == -1, "-1", ss_um_to_steps(-10));
	result("steps_to_um_1", ss_steps_to_um(1) == 10, "10", ss_steps_to_um(1));
	result("steps_to_um_2", ss_steps_to_um(2) == 21, "21", ss_steps_to_um(2));
	result("steps_to_um_8", ss_steps_to_um(8) == 83, "83", ss_steps_to_um(8));
	result("steps_to_um_m3", ss_steps_to_um(-3) == -31, "-31", ss_steps_to_um(-3));

	result("ramp_steps_limits", ss_ramp_steps(100, 1900, 20000) == 90, "90",
	       ss_ramp_steps(100, 1900, 20000));
	result("ramp_steps_equal", ss_ramp_steps(100, 100, 20000) == 0, "0",
	       ss_ramp_steps(100, 100, 20000));
	result("ramp_steps_below", ss_ramp_steps(1900, 100, 20000) == 0, "0",
	       ss_ramp_steps(1900, 100, 20000));
	result("ramp_steps_cal", ss_ramp_steps(200, 2000, 10000) == 198, "198",
	       ss_ramp_steps(200, 2000, 10000));

	shape_case("shape_zero", 0, 100, 1900, 20000, 0, 0, 0, 100, 0);
	shape_case("shape_1", 1, 100, 1900, 20000, 0, 1, 0, 100, 1);
	shape_case("shape_2", 2, 100, 1900, 20000, 1, 0, 1, 223, 1);
	shape_case("shape_3", 3, 100, 1900, 20000, 1, 1, 1, 223, 1);
	shape_case("shape_180", 180, 100, 1900, 20000, 90, 0, 90, 1900, 1);
	shape_case("shape_181", 181, 100, 1900, 20000, 90, 1, 90, 1900, 1);
	shape_case("shape_cal_200", 200, 200, 2000, 10000, 100, 0, 100, 1428, 1);
	shape_case("shape_1000", 1000, 100, 1900, 20000, 90, 820, 90, 1900, 1);
	shape_case("shape_cal_1000", 1000, 200, 2000, 10000, 198, 604, 198, 2000, 1);

	struct ss_shape sh1000;

	ss_move_shape(1000, 100, 1900, 20000, &sh1000);
	result("interval_first_ramp", near(ss_interval_us(0, &sh1000, 100, 20000), 6180), "6180 (10 either way)",
	       ss_interval_us(0, &sh1000, 100, 20000));
	result("interval_cruise", near(ss_interval_us(100, &sh1000, 100, 20000), 526), "526 (10 either way)",
	       ss_interval_us(100, &sh1000, 100, 20000));
	struct ss_shape sh1 = { 0, 1, 0, 100 };

	result("interval_one_step", near(ss_interval_us(0, &sh1, 100, 20000), 10000), "10000 (10 either way)",
	       ss_interval_us(0, &sh1, 100, 20000));
	printf("%d cases, %d passed, %d failed\n", passed + failed, passed, failed);
	return failed == 0 ? 0 : 1;
}
