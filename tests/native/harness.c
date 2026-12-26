/* The C of the trusted nodes, compiled for the host: tests/test_native.py calls it through ctypes. */
#include <string.h>

#include "dev_logic.h"

uint16_t t_data_word(uint32_t seed, uint32_t unit, uint32_t addr, uint32_t txn)
{
	return cg_data_word(seed, unit, addr, txn);
}

uint16_t t_crc16(const uint8_t *p, size_t n)
{
	return cg_crc16(p, n);
}

uint32_t t_crc32(const uint8_t *p, size_t n)
{
	return cg_crc32(p, n);
}

/* 0 and the role, or the reason the page is refused */
const char *t_page(const void *page, uint32_t *role)
{
	const char *why = "";

	return cg_page_payload(page, role, &why) ? "" : why;
}

/* The k-th operation of a client page, walked as the client walks it. */
int t_op(const void *page, uint32_t k, struct cg_op *op, uint8_t *data)
{
	const char *why;
	uint32_t role;
	const struct cg_client_head *h = cg_page_payload(page, &role, &why);
	const uint8_t *at = (const uint8_t *)(h + 1);

	if (k >= h->nops) {
		return -1;
	}
	for (uint32_t i = 0; i < k; i++) {
		const struct cg_op *o = (const struct cg_op *)at;

		at += sizeof(*o) + ((o->nbytes + 3u) & ~3u);
	}
	memcpy(op, at, sizeof(*op));
	memcpy(data, at + sizeof(*op), op->nbytes);
	return op->nbytes;
}

static struct cg_dev dev;
static int coil_events;

static void coil(uint16_t addr, int value, int was, void *ctx)
{
	(void)addr;
	(void)value;
	(void)was;
	(void)ctx;
	coil_events++;
}

int t_dev_init(const void *page)
{
	const char *why;
	uint32_t role;
	const void *payload = cg_page_payload(page, &role, &why);

	coil_events = 0;
	return payload != NULL && cg_dev_init(&dev, payload);
}

int t_dev_find(const uint8_t *buf, int n)
{
	return cg_dev_find(&dev, buf, n);
}

uint16_t t_trim_crc(uint8_t *f, uint16_t n)
{
	return cg_trim_crc(f, n);
}

void t_dev_request(const uint8_t *f, int n, struct cg_reply *r)
{
	cg_dev_request(&dev, f, n, r, coil, NULL);
}

int t_coil_events(void)
{
	return coil_events;
}
