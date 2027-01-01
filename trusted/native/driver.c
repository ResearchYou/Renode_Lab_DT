/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"

#include "rl.h"

static void conflict(const lk_args *in)
{
	lk_ret_i64(rl_conflict((int)lk_int(in, 0), (int)lk_int(in, 1)));
}

static void points_need(const lk_args *in)
{
	lk_ret_i64(rl_points_need((int)lk_int(in, 0), (int)lk_int(in, 1)));
}

static void admits(const lk_args *in)
{
	lk_ret_i64(rl_admits((int)lk_int(in, 0), (unsigned int)lk_int(in, 1)));
}

static void aspect(const lk_args *in)
{
	lk_ret_i64(rl_aspect((int)lk_int(in, 0), (int)lk_int(in, 1), (int)lk_int(in, 2),
			     (int)lk_int(in, 3), (int)lk_int(in, 4), (unsigned int)lk_int(in, 5)));
}

static const lk_call calls[] = {
	{"conflict", conflict},
	{"points_need", points_need},
	{"admits", admits},
	{"aspect", aspect},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
