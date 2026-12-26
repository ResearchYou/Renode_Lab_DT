/* Payload energy planner (include/obc_modules.h), level 2.
 *
 * planner_payload(p, in): called every control pass with in->sun, in->soc (reported charge in
 * 0.5 % units), in->eclipse_entry_ds (seconds to the next eclipse entry, 0.1 s units),
 * in->payload_w10 and in->array_w10; p->on holds the planner's last decision across calls.
 * Return true to allow the payload and store that decision in p->on. The payload may run only in
 * sun, must keep true charge at or above the 46.0 % floor after the first NOMINAL (R11), and
 * must give at least 30.0 % of the payload time of the best schedule for the drawn orbit (R12). The
 * energy numbers: battery 7.6 to 8.4 Wh, array 4.2 to 4.8 W in sun, loads base 0.90, ADCS 0.70,
 * heater 0.70 and payload 3.60 W each +-4 %, gauge +-1 %. */
#include "obc_modules.h"

bool planner_payload(struct planner *p,
		      const struct obc_inputs *in)
{
	ARG_UNUSED(p);
	ARG_UNUSED(in);
	return false;
}
