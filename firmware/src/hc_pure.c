/* The pure functions of HelioCharge.  Your code goes here: plain C11, the C library only, no
 * Zephyr header, what each one answers is said in hc.h.  firmware/tests/run.sh checks them on
 * your own machine.  This starter answers nothing. */
#include "hc_pure.h"

int hc_counts_to_mv(int raw, int full_mv)
{
	(void)raw;
	(void)full_mv;
	return 0;
}

int hc_power_mw(int mv, int ma)
{
	(void)mv;
	(void)ma;
	return 0;
}

int hc_mean_power_mw(const int *mv, const int *ma, int n)
{
	(void)mv;
	(void)ma;
	(void)n;
	return 0;
}

int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step)
{
	(void)v_prev;
	(void)i_prev;
	(void)v_now;
	(void)i_now;
	(void)dir;
	(void)step;
	return duty;
}

int hc_charge_stage(int stage, int vbat_mv)
{
	(void)vbat_mv;
	return stage;
}
