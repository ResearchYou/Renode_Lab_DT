/* The plan page of a trusted node (trusted/tools/plan_page.py writes it). gen_resc.py loads it into
 * flash before the first instruction; a node that does not like it prints PLANERR and stops.
 */
#ifndef CG_PAGE_H
#define CG_PAGE_H

#include <stddef.h>
#include <stdint.h>

#include "cg_data.h"

#define CG_PAGE_ADDR 0x080C0000u
#define CG_PAGE_MAX 0x20000u /* 128 KiB */
#define CG_MAGIC 0x31504743u /* "CGP1" */
#define CG_VERSION 1u

enum cg_role { CG_SCADA = 1, CG_PANEL = 2, CG_FRIDGE = 3, CG_RACK = 4 };
enum cg_opcode { CG_OP_CONNECT = 1, CG_OP_SEND = 2, CG_OP_ABORT = 3, CG_OP_EXPECT_CLOSE = 4 };
enum cg_action {
	CG_NORMAL,
	CG_SILENT,
	CG_BAD_CRC,
	CG_TRUNCATED,
	CG_WRONG_ADDR,
	CG_WRONG_FUNC,
	CG_LATE,
	CG_ACTIONS
};

static const char *const cg_event_names[] = {
	"poll", "mixed", "split", "door_pulse", "twin", "exc01", "exc02", "silent", "absent", "slow",
	"bad_crc", "truncated", "wrong_addr", "wrong_func", "b2b", "late", "late_repeat", "stall",
	"pipe4", "pipe8", "pipe_other", "broadcast", "bcast_follow", "reserved", "reconn_half",
	"reconn_bus", "reconn_clean", "after_reconn", "proto_id", "len300", "len1", "subset",
};
#define CG_EVENTS (sizeof(cg_event_names) / sizeof(cg_event_names[0]))

static const char *const cg_action_names[CG_ACTIONS] = {
	"normal", "silent", "bad_crc", "truncated", "wrong_addr", "wrong_func", "late",
};

struct cg_head {
	uint32_t magic, version, role, length, crc;
};

struct cg_client_head {
	uint32_t seed, level, end_ms, nops;
	uint8_t mac[6], pad[2], ip[4], server[4];
};

/* followed by nbytes bytes, padded to a multiple of 4 */
struct cg_op {
	uint32_t t_ms;
	uint16_t think_ms;
	uint8_t op, event;
	uint16_t n, nbytes, cut0, cut1, pause_ms, nresp, timeout_ms, hold_ms;
};

struct cg_dev_head {
	uint32_t seed, level, end_ms, unit, nrules;
	uint16_t coil_base, disc_base, hold_base, input_base;
	uint32_t map_size;
};

struct cg_rule {
	uint16_t n;
	uint8_t unit, action;
	uint16_t pdu_len, delay_ms;
	uint32_t pdu_crc;
	uint16_t cut0, cut1;
	uint8_t param, pad[3];
};

_Static_assert(sizeof(struct cg_client_head) == 32, "client head");
_Static_assert(sizeof(struct cg_op) == 24, "op");
_Static_assert(sizeof(struct cg_dev_head) == 32, "device head");
_Static_assert(sizeof(struct cg_rule) == 20, "rule");

/* The payload of a good page, or NULL with the reason in *why. */
static inline const void *cg_page_payload(const void *page, uint32_t *role, const char **why)
{
	const struct cg_head *h = page;
	const uint8_t *payload = (const uint8_t *)page + sizeof(*h);

	if (h->magic != CG_MAGIC) {
		*why = "magic";
	} else if (h->version != CG_VERSION) {
		*why = "version";
	} else if (h->length > CG_PAGE_MAX - sizeof(*h)) {
		*why = "length";
	} else if (cg_crc32(payload, h->length) != h->crc) {
		*why = "crc";
	} else {
		*role = h->role;
		return payload;
	}
	return NULL;
}

#endif
