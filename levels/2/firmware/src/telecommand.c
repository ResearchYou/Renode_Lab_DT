/* Telecommands: length, APID, MAC, counter and opcode, in this order; nothing depends on
 * unauthenticated data. */
#include "obc_modules.h"

#define MAC_AT 12u /* header (6), counter (4), opcode, arg */
#define MAC_LEN 8u
#define WINDOW 64u
#define LEAVE_SAFE_U8 110u /* 55.0 % */

static uint32_t be32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static bool mac_ok(const struct tc_state *s, const uint8_t *p)
{
	uint8_t mac[32], diff = 0;

	hmac_sha256(s->key, sizeof(s->key), p, MAC_AT, mac);
	for (size_t i = 0; i < MAC_LEN; i++) {
		diff |= (uint8_t)(mac[i] ^ p[MAC_AT + i]);
	}
	return diff == 0;
}

enum tc_code tc_check(struct tc_state *s, const uint8_t *p, size_t n, struct tc *out)
{
	struct ccsds_hdr h;

	if (n >= MAC_AT) {
		out->counter = be32(&p[6]);
		out->opcode = p[10];
		out->arg = p[11];
	}
	if (n != TC_LEN || ccsds_parse(p, n, &h) != 0) {
		return TC_BAD_LENGTH;
	}
	if (h.apid != OBC_APID) {
		return TC_BAD_APID;
	}
	if (!mac_ok(s, p)) {
		return TC_BAD_MAC;
	}
	/* accepted: last + 1 to last + WINDOW */
	if (out->counter - s->last_counter - 1u >= WINDOW) {
		return TC_BAD_COUNTER;
	}
	/* an authentic, fresh command is spent, whatever the answer */
	s->last_counter = out->counter;
	switch (out->opcode) {
	case TC_NOOP:
	case TC_RESERVED:
		return TC_OK;
	case TC_SET_MODE:
		if (out->arg != MODE_DETUMBLE || s->mode != MODE_SAFE || s->soc < LEAVE_SAFE_U8) {
			return TC_REFUSED;
		}
		return TC_OK;
	default:
		return TC_BAD_OPCODE;
	}
}
