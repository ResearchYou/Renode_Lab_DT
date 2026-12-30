/* CargoLog pure functions, design (c): check-bit masks, 32-bit words; the newer number by its distance. */
#include "cl_pure.h"

static uint32_t masks[11][62];
static int masks_ready;

static void build_masks(void)
{
	if (masks_ready)
		return;
	for (unsigned k = 0; k < 11; k++)
		for (unsigned j = 0; j < 62; j++)
			masks[k][j] = 0;
	unsigned di = 0;
	for (unsigned pos = 1; pos <= 1995; pos++) {
		if ((pos & (pos - 1)) == 0)
			continue;
		unsigned word = di >> 5, bit = di & 31;
		for (unsigned k = 0; k < 11; k++)
			if (pos & (1u << k))
				masks[k][word] |= 1u << bit;
		di++;
	}
	masks_ready = 1;
}

static uint32_t crc32_words(const uint8_t *p, unsigned n)
{
	uint32_t c = 0xFFFFFFFFu;
	for (unsigned i = 0; i < n; i++) {
		c ^= p[i];
		for (unsigned j = 0; j < 8; j++)
			c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
	}
	return ~c;
}

uint16_t cl_code(const uint8_t prot[248])
{
	build_masks();
	uint32_t w[62];
	for (unsigned i = 0; i < 62; i++) {
		const uint8_t *q = prot + 4 * i;
		w[i] = (uint32_t)q[0] | ((uint32_t)q[1] << 8) |
		       ((uint32_t)q[2] << 16) | ((uint32_t)q[3] << 24);
	}
	uint32_t check = 0;
	for (unsigned k = 0; k < 11; k++) {
		uint32_t p = 0;
		for (unsigned i = 0; i < 62; i++)
			p ^= (uint32_t)__builtin_parity(w[i] & masks[k][i]);
		if (p)
			check |= 1u << k;
	}
	uint32_t ones = 0;
	for (unsigned i = 0; i < 62; i++)
		ones += (uint32_t)__builtin_popcount(w[i]);
	unsigned parity = (ones + (unsigned)__builtin_popcount(check)) & 1u;
	return (uint16_t)(0xF000u | (parity << 11) | check);
}

static void put16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
}

static void put32(uint8_t *p, uint32_t v)
{
	for (unsigned i = 0; i < 4; i++)
		p[i] = (uint8_t)(v >> (8 * i));
}

static uint32_t get32(const uint8_t *p)
{
	uint32_t v = 0;
	for (unsigned i = 0; i < 4; i++)
		v |= (uint32_t)p[i] << (8 * i);
	return v;
}

void cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq,
	     const uint8_t data[CL_DATA])
{
	put16(page, lpn);
	put32(page + 2, seq);
	for (unsigned i = 0; i < CL_DATA; i++)
		page[6 + i] = data[i];
	put32(page + 198, crc32_words(page, 198));
	for (unsigned i = 202; i < 248; i++)
		page[i] = 0xFF;
	put16(page + 248, cl_code(page));
	for (unsigned i = 250; i < CL_PAGE; i++)
		page[i] = 0xFF;
}

static int flip_pos(uint8_t page[CL_PAGE], unsigned pos, unsigned w)
{
	if (pos == 0 || pos > 2047)
		return -1;
	if ((pos & (pos - 1)) == 0) {
		if (pos > 1024)
			return -1;
		put16(page + 248, (uint16_t)(w ^ pos));
		return 0;
	}
	if (pos > 1995)
		return -1;
	unsigned lg = 31u - (unsigned)__builtin_clz(pos);
	unsigned di = pos - 2u - lg;
	page[di >> 3] ^= (uint8_t)(1u << (di & 7));
	return 0;
}

enum cl_fix cl_correct(uint8_t page[CL_PAGE])
{
	build_masks();
	uint32_t v[62];
	for (unsigned i = 0; i < 62; i++) {
		const uint8_t *q = page + 4 * i;
		v[i] = (uint32_t)q[0] | ((uint32_t)q[1] << 8) |
		       ((uint32_t)q[2] << 16) | ((uint32_t)q[3] << 24);
	}
	unsigned syn = 0;
	for (unsigned k = 0; k < 11; k++) {
		uint32_t p = 0;
		for (unsigned i = 0; i < 62; i++)
			p ^= (uint32_t)__builtin_parity(v[i] & masks[k][i]);
		if (p)
			syn |= 1u << k;
	}
	unsigned w = (unsigned)page[248] | ((unsigned)page[249] << 8);
	unsigned ones = 0;
	for (unsigned i = 0; i < 62; i++)
		ones += (uint32_t)__builtin_popcount(v[i]);
	for (unsigned k = 0; k < 11; k++)
		if (w & (1u << k)) {
			syn ^= 1u << k;
			ones++;
		}
	if (w & 0x800u)
		ones++;
	if ((w & 0xF000u) != 0xF000u)
		return CL_BROKEN;
	unsigned parity = ones & 1u;
	if (syn == 0 && parity == 0)
		return CL_CLEAN;
	if (syn == 0) {
		put16(page + 248, (uint16_t)(w ^ 0x800u));
		return CL_CORRECTED;
	}
	if (parity == 0)
		return CL_BROKEN;
	if (flip_pos(page, syn, w) < 0)
		return CL_BROKEN;
	return CL_CORRECTED;
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	unsigned all = 0xFFFFFFFFu;
	for (unsigned i = 0; i < CL_PAGE / 4; i++) {
		const uint8_t *q = page + 4 * i;
		uint32_t x = (uint32_t)q[0] | ((uint32_t)q[1] << 8) |
			     ((uint32_t)q[2] << 16) | ((uint32_t)q[3] << 24);
		all &= x;
	}
	if (all == 0xFFFFFFFFu && page[255] == 0xFF)
		return CL_BLANK;
	if (cl_correct(page) == CL_BROKEN)
		return CL_BAD;
	unsigned w = (unsigned)page[248] | ((unsigned)page[249] << 8);
	if ((w & 0xF000u) != 0xF000u)
		return CL_BAD;
	for (unsigned i = 202; i < 248; i++)
		if (page[i] != 0xFF)
			return CL_BAD;
	uint16_t l = (uint16_t)(page[0] | ((uint16_t)page[1] << 8));
	if (l >= CL_LPNS)
		return CL_BAD;
	if (get32(page + 198) != crc32_words(page, 198))
		return CL_BAD;
	if (lpn)
		*lpn = l;
	if (seq)
		*seq = get32(page + 2);
	return CL_GOOD;
}

bool cl_newer(uint32_t seq, bool have, uint32_t have_seq)
{
	if (!have)
		return true;
	return (int32_t)(seq - have_seq) > 0;
}
