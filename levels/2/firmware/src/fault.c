/* Faults of the other units (include/obc_modules.h), level 2.
 *
 * fault_step(f, in, now_ms): called every control pass with the inputs and the bench time in ms;
 * f holds the state across calls. Return fault_out {payload_off, adcs_off} to keep that load off.
 * A payload latch-up is 3 consecutive EPS reports (in->eps_new true) with in->payload_w10 > 40
 * (above 4.0 W): keep the payload off for at least 2000 ms; inrush (two reports at 4.5 W) and
 * 4.0 W reports are normal and must not switch it off. An ADCS that sends no rate report
 * (in->rate_new) for 500 ms while its switch bit 0 is on is to be kept off for 1000 ms and then
 * allowed again; a 400 ms gap is normal. */
#include "obc_modules.h"

struct fault_out fault_step(struct fault *f, const struct obc_inputs *in,
			    uint32_t now_ms)
{
	struct fault_out out = {false, false};

	ARG_UNUSED(f);
	ARG_UNUSED(in);
	ARG_UNUSED(now_ms);
	return out;
}
