/* When to run the payload: only in sun, and only if the sun that is left still charges the battery
 * to what the next eclipse needs, with 20 points of reserve. */
#include "obc_modules.h"

#define FLOOR_U8 92    /* 46 %, in 0.5 % steps */
#define ECLIPSE_U8 28  /* one eclipse in NOMINAL takes up to 14 % */
#define RESERVE_U8 40  /* 20 points */
#define HYSTERESIS_U8 2

bool planner_payload(struct planner *p, const struct obc_inputs *in)
{
	/* Gain without the payload: the array's lowest 4.2 W less 1.6 W of loads at +4 %, on the
	 * largest battery, 8.4 Wh: 0.922 % per bench second (one bench second is 110 s of orbit).
	 * The last second is kept out. */
	int left_ds = (int)in->eclipse_entry_ds - 10;
	int gain_u8 = left_ds > 0 ? left_ds * 1845 / 10000 : 0;
	int needed_u8 = FLOOR_U8 + ECLIPSE_U8 + RESERVE_U8 + (p->on ? 0 : HYSTERESIS_U8);

	p->on = in->sun && in->soc + gain_u8 >= needed_u8;
	return p->on;
}
