/* The plan of one run, as a page of data that gen_resc.py loads into the MRAM bank of a trusted node
 * before its first instruction, so that the node's ELF is the same for every seed. A head (magic,
 * version, node, length and CRC of what follows), then the node's struct. All words little-endian.
 * trusted/tools/plan_page.py writes it. */
#ifndef CS_PLAN_PAGE_H
#define CS_PLAN_PAGE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define CS_PAGE_MAGIC 0x31505343u /* "CSP1" */
#define CS_PAGE_VERSION 2u
#define CS_NODE_BUS 1u
#define CS_NODE_RADIO 2u
#ifndef CS_PAGE_ADDR
#define CS_PAGE_ADDR ((const void *)0x60000000u)
#endif

struct cs_page_head {
	uint32_t magic, version, node, length, crc;
};

struct cs_bus_plan {
	uint32_t seed, level, end_ms;
	uint32_t p_sun_uw, cap_mwh, load_1e4;
	int32_t bias_mp;
	uint32_t soc0_mp, t0_ms, rate0_x100, decay_num;
	uint32_t phase_eps_ms, phase_orbit_ms, phase_adcs_ms;
	uint32_t rate2_ms, adcs_gap_ms;
	uint32_t sun_ms, orbit_ms, orbit_ratio; /* orbit_ratio: seconds of orbit per bench second */
	uint32_t l1_end_ms;
};

#define CS_DECAY_DEN 1000000000ULL /* of decay_num: the ADCS-on decay per 100 ms */

#define CS_TRIG_TIME 0u
#define CS_TRIG_SOC545 1u
#define CS_TRIG_SOC550 2u
#define CS_TRIG_AFTER_REFUSE 3u
#define CS_TRIG_CUT1_REPLAY 4u
#define CS_TRIG_CUT1_NEXT 5u
#define CS_TRIG_CUT2_REPLAY 6u
#define CS_TRIG_CUT2_NEXT 7u
#define CS_CMD_MAX 40u

struct cs_plan_cmd {
	uint32_t trigger, time_ms, expect, cut, counter, opcode, arg;
	uint8_t data[20];
};

struct cs_radio_plan {
	uint32_t seed, level, end_ms, cmd_count;
	struct cs_plan_cmd cmds[CS_CMD_MAX];
};

static inline uint32_t cs_page_crc(const uint8_t *p, size_t n)
{
	uint32_t crc = 0xFFFFFFFFu;

	while (n-- > 0u) {
		crc ^= *p++;
		for (int i = 0; i < 8; i++) {
			crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
		}
	}
	return ~crc;
}

/* Copy the plan of `node`, n bytes, from the page; false if the page is not a good one of this node. */
static inline bool cs_page_read(uint32_t node, void *plan, size_t n)
{
	const uint8_t *page = CS_PAGE_ADDR;
	struct cs_page_head head;

	memcpy(&head, page, sizeof(head));
	if (head.magic != CS_PAGE_MAGIC || head.version != CS_PAGE_VERSION || head.node != node ||
	    head.length != n) {
		return false;
	}
	memcpy(plan, page + sizeof(head), n);
	return cs_page_crc(plan, n) == head.crc;
}

#endif
