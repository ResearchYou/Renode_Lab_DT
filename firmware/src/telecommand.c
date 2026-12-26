/* TODO: telecommand checks in order (length, APID, MAC, counter window, opcode) and the
 * acknowledgement code of the interface (include/obc_modules.h). */
#include "obc_modules.h"

enum tc_code tc_check(struct tc_state *s, const uint8_t *p, size_t n, struct tc *out)
{
	ARG_UNUSED(s);
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	if (out != NULL) {
		out->counter = 0;
		out->opcode = 0;
		out->arg = 0;
	}
	return TC_BAD_LENGTH;
}
