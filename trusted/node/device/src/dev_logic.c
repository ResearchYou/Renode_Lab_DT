#include "dev_logic.h"

#include <string.h>

bool cg_dev_init(struct cg_dev *d, const void *payload)
{
	memset(d, 0, sizeof(*d));
	d->h = payload;
	d->rules = (const struct cg_rule *)(d->h + 1);
	if (d->h->nrules > CG_MAX_RULES || d->h->map_size > CG_MAP_MAX) {
		return false;
	}
	for (uint32_t i = 0; i < d->h->map_size; i++) {
		if (cg_data_word(d->h->seed, d->h->unit, d->h->coil_base + i, 0) & 1) {
			d->coils[i / 8] |= 1u << (i % 8);
		}
	}
	return true;
}

static bool crc_ok(const uint8_t *f, int n)
{
	return n >= 4 && cg_crc16(f, n - 2) == (uint16_t)(f[n - 2] | (f[n - 1] << 8));
}

uint16_t cg_trim_crc(uint8_t *frame, uint16_t len)
{
	while (len > 3 && crc_ok(frame, len)) {
		len--;
	}
	return len;
}

/* The length of a request frame by its function code, 0 when the code does not say. */
static int request_len(const uint8_t *f, int n)
{
	if (f[1] >= 1 && f[1] <= 6) {
		return 8;
	}
	if ((f[1] == 15 || f[1] == 16) && n > 6) {
		return 9 + f[6];
	}
	return 0;
}

int cg_dev_find(const struct cg_dev *d, const uint8_t *buf, int n)
{
	if (n >= 4 && (buf[0] == d->h->unit || buf[0] == 0) && crc_ok(buf, n)) {
		return 0;
	}
	/* A request that followed other bytes too closely to be cut off by silence. */
	for (int i = 1; i <= n - 8; i++) {
		if ((buf[i] == d->h->unit || buf[i] == 0) && request_len(buf + i, n - i) == n - i &&
		    crc_ok(buf + i, n - i)) {
			return i;
		}
	}
	return -1;
}

static const struct cg_rule *take_rule(struct cg_dev *d, uint8_t unit, const uint8_t *pdu, int n)
{
	uint32_t crc = cg_crc32(pdu, n);

	for (uint32_t i = 0; i < d->h->nrules; i++) {
		const struct cg_rule *r = &d->rules[i];

		if (!(d->used[i / 8] & (1u << (i % 8))) && r->unit == unit && r->pdu_len == n &&
		    r->pdu_crc == crc) {
			d->used[i / 8] |= 1u << (i % 8);
			return r;
		}
	}
	return NULL;
}

static uint16_t be16(const uint8_t *p)
{
	return (uint16_t)((p[0] << 8) | p[1]);
}

static void set_coil(struct cg_dev *d, uint32_t at, int value, cg_coil_fn coil, void *ctx)
{
	int was = (d->coils[at / 8] >> (at % 8)) & 1;

	if (value) {
		d->coils[at / 8] |= 1u << (at % 8);
	} else {
		d->coils[at / 8] &= ~(1u << (at % 8));
	}
	if (coil != NULL) {
		coil((uint16_t)(d->h->coil_base + at), value, was, ctx);
	}
}

/* Executes the request PDU and writes the answer PDU to out; returns its length. */
static int execute(struct cg_dev *d, const uint8_t *pdu, int n, uint8_t *out, cg_coil_fn coil,
		   void *ctx)
{
	uint8_t fc = pdu[0];
	uint8_t code = 0;
	uint16_t addr = 0, qty = 1, base = 0;

	out[0] = fc;
	if (!((fc >= 1 && fc <= 6) || fc == 15 || fc == 16)) {
		code = 1;
		goto exception;
	}
	if (n < 5) {
		code = 3;
		goto exception;
	}
	addr = be16(pdu + 1);
	if (fc != 5 && fc != 6) {
		qty = be16(pdu + 3);
	}
	if ((fc == 5 && be16(pdu + 3) != 0 && be16(pdu + 3) != 0xFF00) || qty == 0 ||
	    qty > ((fc <= 2) ? 2000 : 125) ||
	    ((fc == 15 || fc == 16) && (n < 6 || n != 6 + pdu[5] ||
					pdu[5] != (fc == 15 ? (qty + 7) / 8 : 2 * qty))) ||
	    ((fc <= 6) && n != 5)) {
		code = 3;
		goto exception;
	}
	base = (fc == 1 || fc == 5 || fc == 15) ? d->h->coil_base
	       : (fc == 2)                      ? d->h->disc_base
	       : (fc == 4)                      ? d->h->input_base
						: d->h->hold_base;
	if (addr < base || (uint32_t)addr + qty > (uint32_t)base + d->h->map_size) {
		code = 2;
		goto exception;
	}
	switch (fc) {
	case 1:
	case 2: {
		int bytes = (qty + 7) / 8;

		out[1] = bytes;
		memset(out + 2, 0, bytes);
		for (int i = 0; i < qty; i++) {
			uint32_t at = addr - base + i;
			int bit = (fc == 1) ? (d->coils[at / 8] >> (at % 8)) & 1
					    : cg_data_word(d->h->seed, d->h->unit, addr + i, d->txn) & 1;

			out[2 + i / 8] |= bit << (i % 8);
		}
		return 2 + bytes;
	}
	case 3:
	case 4:
		out[1] = 2 * qty;
		for (int i = 0; i < qty; i++) {
			uint16_t w = cg_data_word(d->h->seed, d->h->unit, addr + i, d->txn);

			out[2 + 2 * i] = w >> 8;
			out[3 + 2 * i] = w & 0xFF;
		}
		return 2 + 2 * qty;
	case 5:
		set_coil(d, addr - base, pdu[3] == 0xFF, coil, ctx);
		break;
	case 15:
		for (int i = 0; i < qty; i++) {
			set_coil(d, addr - base + i, (pdu[6 + i / 8] >> (i % 8)) & 1, coil, ctx);
		}
		break;
	default:
		break; /* registers written are not kept: a read is hashed data */
	}
	memcpy(out + 1, pdu + 1, 4);
	return 5;

exception:
	out[0] = fc | 0x80;
	out[1] = code;
	return 2;
}

static void seal(struct cg_reply *r, int body)
{
	uint16_t crc = cg_crc16(r->frame, body);

	r->frame[body] = crc & 0xFF;
	r->frame[body + 1] = crc >> 8;
	r->len = body + 2;
}

void cg_dev_request(struct cg_dev *d, const uint8_t *f, int n, struct cg_reply *r, cg_coil_fn coil,
		    void *ctx)
{
	uint8_t unit = f[0];
	const uint8_t *pdu = f + 1;
	int plen = n - 3;
	const struct cg_rule *rule = take_rule(d, unit, pdu, plen);
	int out;

	memset(r, 0, offsetof(struct cg_reply, frame));
	r->txn = ++d->txn;
	r->n = rule ? rule->n : 0;
	r->action = rule ? rule->action : CG_NORMAL;
	r->delay_ms = rule ? rule->delay_ms : CG_DEFAULT_DELAY_MS;
	out = execute(d, pdu, plen, r->frame + 1, coil, ctx);
	if (unit == 0 || r->action == CG_SILENT) {
		return;
	}
	r->frame[0] = unit;
	seal(r, 1 + out);
	switch (r->action) {
	case CG_BAD_CRC:
		r->frame[r->len - 1] ^= 0x5A;
		break;
	case CG_TRUNCATED:
		r->len = (r->len > rule->param + 2) ? r->len - rule->param : 2;
		r->len = cg_trim_crc(r->frame, r->len);
		break;
	case CG_WRONG_ADDR:
		r->frame[0] = rule->param;
		seal(r, 1 + out);
		break;
	case CG_WRONG_FUNC:
		r->frame[1] = rule->param;
		seal(r, 1 + out);
		break;
	default:
		break;
	}
	if (rule != NULL && rule->cut0 > 0 && rule->cut0 < r->len) {
		r->cut0 = rule->cut0;
		r->cut1 = (rule->cut1 > rule->cut0 && rule->cut1 < r->len) ? rule->cut1 : 0;
	}
}
