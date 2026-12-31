/* CargoLog pure functions, design (d) as first written: the overall parity is never consulted, so two
 * flips that name a harmless place pass for one, and a page cut after 249 bytes is good here and not at the depot. */
#include "cl_pure.h"

static uint32_t crc32_bytes(const uint8_t *p, unsigned n)
{
	uint32_t c = 0xFFFFFFFFu;
	for (unsigned i = 0; i < n; i++) {
		c ^= p[i];
		for (unsigned b = 0; b < 8; b++)
			c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
	}
	return ~c;
}

uint16_t cl_code(const uint8_t prot[248])
{
	unsigned chk = 0, dataones = 0;
	for (unsigned i = 0; i < 1984; i++) {
		if (!(prot[i >> 3] & (1u << (i & 7))))
			continue;
		dataones++;
		/* position of data bit i is the (i+1)-th non-power of two */
		unsigned pos = 0, seen = 0;
		for (unsigned p = 1; p <= 1995; p++) {
			if ((p & (p - 1)) == 0)
				continue;
			if (seen == i) {
				pos = p;
				break;
			}
			seen++;
		}
		chk ^= pos;
	}
	unsigned par = (dataones + (unsigned)__builtin_popcount(chk)) & 1u;
	return (uint16_t)(0xF000u | (par << 11) | chk);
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
	put32(page + 198, crc32_bytes(page, 198));
	for (unsigned i = 202; i < 248; i++)
		page[i] = 0xFF;
	put16(page + 248, cl_code(page));
	for (unsigned i = 250; i < CL_PAGE; i++)
		page[i] = 0xFF;
}

static unsigned syndrome(const uint8_t page[CL_PAGE])
{
	uint16_t w = (uint16_t)(page[248] | ((uint16_t)page[249] << 8));
	unsigned syn = 0, di = 0;
	for (unsigned pos = 1; pos <= 1995; pos++) {
		if ((pos & (pos - 1)) == 0)
			continue;
		if (page[di >> 3] & (1u << (di & 7)))
			syn ^= pos;
		di++;
	}
	for (unsigned k = 0; k < 11; k++)
		if (w & (1u << k))
			syn ^= 1u << k;
	return syn;
}

static unsigned overall_parity(const uint8_t page[CL_PAGE])
{
	unsigned ones = 0;
	for (unsigned i = 0; i < 248; i++)
		ones += (unsigned)__builtin_popcount(page[i]);
	uint16_t w = (uint16_t)(page[248] | ((uint16_t)page[249] << 8));
	ones += (unsigned)__builtin_popcount(w & 0x7FFu);
	if (w & 0x800u)
		ones++;
	return ones & 1u;
}

static void flip_named(uint8_t page[CL_PAGE], unsigned syn)
{
	uint16_t w = (uint16_t)(page[248] | ((uint16_t)page[249] << 8));
	if (syn == 0 || syn > 2047)
		return;
	if ((syn & (syn - 1)) == 0) {
		if (syn <= 1024)
			put16(page + 248, (uint16_t)(w ^ syn));
		return;
	}
	if (syn > 1995)
		return;
	unsigned lg = 31u - (unsigned)__builtin_clz(syn);
	unsigned di = syn - 2u - lg;
	page[di >> 3] ^= (uint8_t)(1u << (di & 7));
}

enum cl_fix cl_correct(uint8_t page[CL_PAGE])
{
	unsigned syn = syndrome(page);
	unsigned par = overall_parity(page);
	uint16_t w = (uint16_t)(page[248] | ((uint16_t)page[249] << 8));
	/* the check bits name the place; the parity bit is never consulted here */
	if (syn != 0)
		flip_named(page, syn);
	if (syn == 0 && par == 1) {
		w = (uint16_t)(page[248] | ((uint16_t)page[249] << 8));
		put16(page + 248, (uint16_t)(w ^ 0x800u));
	}
	if (get32(page + 198) != crc32_bytes(page, 198))
		return CL_BROKEN;
	if (syn == 0 && par == 0)
		return CL_CLEAN;
	return CL_CORRECTED;
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	unsigned ff = 1;
	for (unsigned i = 0; i < CL_PAGE; i++)
		if (page[i] != 0xFF) {
			ff = 0;
			break;
		}
	if (ff)
		return CL_BLANK;
	if (cl_correct(page) == CL_BROKEN)
		return CL_BAD;
	uint16_t l = (uint16_t)(page[0] | ((uint16_t)page[1] << 8));
	if (l >= CL_LPNS)
		return CL_BAD;
	if (get32(page + 198) != crc32_bytes(page, 198))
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
	return seq > have_seq;
}
