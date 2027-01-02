/* The host suite's calls. No expected value here: the participant's code can read this file.
 *
 * Linked with the participant's hc_pure.c (or a design of tests/data/pure). Every answer is
 * only what the function returned and left in *dir; the last number of a call with pointers is
 * 0 when the guard words before and after the arrays and *dir are intact. */
#include "labkit_producer.h"

#include "hc.h"

#define GUARD 16
#define GPAT 0x5a5a5a5a
#define NMAX 64

static int box_v[GUARD + NMAX + GUARD], box_i[GUARD + NMAX + GUARD];

/* The array of n numbers sits between two guards: a write at [-1] or [n] is seen. */
static int *fill(int *box, int n, const uint8_t *bytes)
{
	for (int k = 0; k < GUARD + NMAX + GUARD; k++)
		box[k] = GPAT;
	memcpy(box + GUARD, bytes, (size_t)n * sizeof(int));
	return box + GUARD;
}

static int intact(const int *box, int n, const uint8_t *bytes)
{
	for (int k = 0; k < GUARD + NMAX + GUARD; k++) {
		if ((k < GUARD || k >= GUARD + n) && box[k] != GPAT)
			return 0;
	}
	return memcmp(box + GUARD, bytes, (size_t)n * sizeof(int)) == 0;
}

static void drv_counts(const lk_args *in)
{
	lk_ret_i64(hc_counts_to_mv((int)lk_int(in, 0), (int)lk_int(in, 1)));
}

static void drv_power(const lk_args *in)
{
	lk_ret_i64(hc_power_mw((int)lk_int(in, 0), (int)lk_int(in, 1)));
}

static void drv_mean(const lk_args *in)
{
	int n = (int)lk_int(in, 2);
	const uint8_t *vb = lk_bytes(in, 0), *ib = lk_bytes(in, 1);
	int *mv, *ma, out;

	if (n < 1 || n > NMAX || lk_len(in, 0) != (size_t)n * 4 || lk_len(in, 1) != (size_t)n * 4)
		lk_die("bad arrays");
	mv = fill(box_v, n, vb);
	ma = fill(box_i, n, ib);
	out = hc_mean_power_mw(mv, ma, n);
	lk_ret_i64(out);
	lk_ret_i64(intact(box_v, n, vb) && intact(box_i, n, ib) ? 0 : 1);
}

static void drv_step(const lk_args *in)
{
	struct {
		int pre[GUARD];
		int dir;
		int post[GUARD];
	} box;
	int out, bad = 0;

	for (int k = 0; k < GUARD; k++)
		box.pre[k] = box.post[k] = GPAT;
	box.dir = (int)lk_int(in, 5);
	out = hc_step((int)lk_int(in, 0), (int)lk_int(in, 1), (int)lk_int(in, 2),
		      (int)lk_int(in, 3), (int)lk_int(in, 4), &box.dir, (int)lk_int(in, 6));
	for (int k = 0; k < GUARD; k++)
		bad |= box.pre[k] != GPAT || box.post[k] != GPAT;
	lk_ret_i64(out);
	lk_ret_i64(box.dir);
	lk_ret_i64(bad);
}

static void drv_stage(const lk_args *in)
{
	lk_ret_i64(hc_charge_stage((int)lk_int(in, 0), (int)lk_int(in, 1)));
}

static const lk_call calls[] = {
	{"counts", drv_counts}, {"power", drv_power}, {"mean", drv_mean},
	{"step", drv_step},     {"stage", drv_stage},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
