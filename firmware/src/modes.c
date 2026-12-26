/* Mode machine and switch table (include/obc_modules.h).
 *
 * modes_step(m, in): one control call with the current inputs; in->eps_new is true in the call
 * after an EPS report, in->rate_new after an ADCS_RATE report and in->leave_safe after an
 * accepted SET_MODE DETUMBLE. m holds the state across calls; return the mode after the call.
 * Any mode, when in->eps_new is true and in->soc < 80 (below 40.0 %), enters SAFE; SAFE leaves to
 * DETUMBLE only when in->leave_safe is true. DETUMBLE enters NOMINAL after 10 consecutive rate
 * reports with in->rate_x100 < 200 (below 2.00 deg/s); NOMINAL returns to DETUMBLE after 3
 * consecutive with in->rate_x100 > 500 (above 5.00 deg/s); entering a mode clears the counts.
 *
 * modes_switches(mode, in, payload_ok): requested switches for the mode table. ADCS is off in
 * SAFE and on otherwise; HEATER is on in eclipse (in->sun false); PAYLOAD is on only in NOMINAL,
 * in sun, when payload_ok is true. */
#include "obc_modules.h"

enum obc_mode modes_step(struct modes *m,
			 const struct obc_inputs *in)
{
	ARG_UNUSED(in);
	return m->mode;
}

struct switches modes_switches(enum obc_mode mode,
			       const struct obc_inputs *in, bool payload_ok)
{
	struct switches sw = {false, false, false};

	ARG_UNUSED(mode);
	ARG_UNUSED(in);
	ARG_UNUSED(payload_ok);
	return sw;
}
