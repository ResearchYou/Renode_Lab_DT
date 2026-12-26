/* What a trusted RTU device does with the bytes it saw: find a request in them and build the reply the
 * plan asks for. No Zephyr here: tests/test_native.py compiles it for the host.
 */
#ifndef CG_DEV_LOGIC_H
#define CG_DEV_LOGIC_H

#include <stdbool.h>

#include "cg_page.h"

#define CG_MAX_RULES 1024
#define CG_MAP_MAX 256
#define CG_FRAME_MAX 260
#define CG_DEFAULT_DELAY_MS 20 /* for a request the plan does not know */

struct cg_dev {
	const struct cg_dev_head *h;
	const struct cg_rule *rules;
	uint32_t txn;                    /* requests handled so far */
	uint8_t used[CG_MAX_RULES / 8];
	uint8_t coils[CG_MAP_MAX / 8];
};

struct cg_reply {
	uint32_t txn;
	uint16_t n;          /* request number of the plan, 0: unknown to the plan */
	uint8_t action;
	uint16_t delay_ms, cut0, cut1;
	uint16_t len;        /* 0: nothing to send */
	uint8_t frame[CG_FRAME_MAX];
};

typedef void (*cg_coil_fn)(uint16_t addr, int value, int was, void *ctx);

bool cg_dev_init(struct cg_dev *d, const void *payload);
/* Offset of a request for this unit (or a broadcast) that ends where buf ends, or -1. */
int cg_dev_find(const struct cg_dev *d, const uint8_t *buf, int n);
/* Removes one more byte while the frame left ends in the CRC of the bytes before it. */
uint16_t cg_trim_crc(uint8_t *frame, uint16_t len);
/* f[0..n): a frame cg_dev_find accepted, CRC included. */
void cg_dev_request(struct cg_dev *d, const uint8_t *f, int n, struct cg_reply *r, cg_coil_fn coil,
		    void *ctx);

#endif
