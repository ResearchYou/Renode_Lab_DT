/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"

#include "ss.h"

static void um_to_steps(const lk_args *in)
{
	lk_ret_i64(ss_um_to_steps((int32_t)lk_int(in, 0)));
}

static void steps_to_um(const lk_args *in)
{
	lk_ret_i64(ss_steps_to_um((int32_t)lk_int(in, 0)));
}

static void ramp_steps(const lk_args *in)
{
	lk_ret_u64(ss_ramp_steps((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1),
				 (uint32_t)lk_int(in, 2)));
}

static void move_shape(const lk_args *in)
{
	struct ss_shape sh = { 0, 0, 0, 0 };

	ss_move_shape((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1),
		      (uint32_t)lk_int(in, 2), (uint32_t)lk_int(in, 3), &sh);
	lk_ret_u64(sh.n_up);
	lk_ret_u64(sh.n_cruise);
	lk_ret_u64(sh.n_down);
	lk_ret_u64(sh.v_peak);
}

static void interval_us(const lk_args *in)
{
	struct ss_shape sh;

	sh.n_up = (uint32_t)lk_int(in, 1);
	sh.n_cruise = (uint32_t)lk_int(in, 2);
	sh.n_down = (uint32_t)lk_int(in, 3);
	sh.v_peak = (uint32_t)lk_int(in, 4);
	lk_ret_u64(ss_interval_us((uint32_t)lk_int(in, 0), &sh,
				  (uint32_t)lk_int(in, 5), (uint32_t)lk_int(in, 6)));
}

static const lk_call calls[] = {
	{"um_to_steps", um_to_steps},
	{"steps_to_um", steps_to_um},
	{"ramp_steps", ramp_steps},
	{"move_shape", move_shape},
	{"interval_us", interval_us},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
