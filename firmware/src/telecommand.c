/* Telecommands (include/obc_modules.h).
 *
 * tc_check(s, p, n, out): judge the n-byte telecommand at p against the 16-byte key s->key, the
 * last accepted counter s->last_counter, the current mode s->mode and the reported state of
 * charge s->soc (0.5 % units; 110 is 55.0 %). When n >= 12 fill out->counter (u32 big-endian at
 * bytes 6..9), out->opcode (byte 10) and out->arg (byte 11). Return a tc_code: checks in the
 * order length (1), APID 0x02A (2), the 8-byte MAC from HMAC-SHA-256 of bytes 0..11 (3), the
 * counter window last + 1 to last + 64 (4), opcode (5); 6 when an otherwise valid SET_MODE
 * (opcode 1) has arg != 1, or the mode is not SAFE, or s->soc < 110; 0 when accepted. An
 * authentic fresh command (answer 0, 5 or 6) replaces s->last_counter with out->counter; a
 * command refused before the counter check leaves it unchanged. */
#include "obc_modules.h"

enum tc_code tc_check(struct tc_state *s, const uint8_t *p, size_t n,
		      struct tc *out)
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
