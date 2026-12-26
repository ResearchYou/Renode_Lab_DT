/* When to run the payload: only in sun, and only if the sun that is left still charges the battery
 * to what the next eclipse needs, with 20 points of reserve. Given at level 1. */
#include "obc_modules.h"

/* In 0.5 % steps: floor 46 % + one eclipse in NOMINAL 14 % + reserve 20 %. */
#define NEEDED_U8 160
#define HYSTERESIS_U8 2

bool planner_payload(struct planner *p, const struct obc_inputs *in)
{
	/* Gain without the payload: (4.2 W - 1.6 W x 1.04) on 8.4 Wh = 0.922 % per bench second (one
	 * bench second is 110 s of orbit), keeping the last second out. */
	int left_ds = (int)in->eclipse_entry_ds - 10;
	int gain_u8 = left_ds > 0 ? left_ds * 1845 / 10000 : 0;

	p->on = in->sun && in->soc + gain_u8 >= NEEDED_U8 + (p->on ? 0 : HYSTERESIS_U8);
	return p->on;
}
