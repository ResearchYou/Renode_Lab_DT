/* CargoLog pure functions, design (a) with an own condition: bytes 202..247 must be FF after the repair.
 * The depot does not look at them, so a page cut after 249 bytes is lost here and not there. */
#include "cl_pure.h"

static uint32_t crc32_bytes(const uint8_t *p, unsigned n)
{
	uint32_t crc = 0xFFFFFFFFu;
	for (unsigned i = 0; i < n; i++) {
		crc ^= p[i];
		for (unsigned b = 0; b < 8; b++)
			crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
	}
	return ~crc;
}

uint16_t cl_code(const uint8_t prot[248])
{
	unsigned check = 0, ones = 0, di = 0;
	for (unsigned pos = 1; pos <= 1995; pos++) {
		if ((pos & (pos - 1)) == 0)
			continue;
		if (prot[di >> 3] & (1u << (di & 7))) {
			check ^= pos;
			ones++;
		}
		di++;
	}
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
	put32(page + 198, crc32_bytes(page, 198));
	for (unsigned i = 202; i < 248; i++)
		page[i] = 0xFF;
	put16(page + 248, cl_code(page));
	for (unsigned i = 250; i < CL_PAGE; i++)
		page[i] = 0xFF;
}

enum cl_fix cl_correct(uint8_t page[CL_PAGE])
{
	unsigned w = (unsigned)page[248] | ((unsigned)page[249] << 8);
	unsigned syn = 0, ones = 0, di = 0;
	for (unsigned pos = 1; pos <= 1995; pos++) {
		if ((pos & (pos - 1)) == 0)
			continue;
		if (page[di >> 3] & (1u << (di & 7))) {
			syn ^= pos;
			ones++;
		}
		di++;
	}
	for (unsigned k = 0; k < 11; k++)
		if (w & (1u << k)) {
			syn ^= (1u << k);
			ones++;
		}
	if (w & 0x800u)
		ones++;
	if ((w & 0xF000u) != 0xF000u)
		return CL_BROKEN;
	unsigned parity = ones & 1u;
	if (syn == 0 && parity == 0)
		return CL_CLEAN;
	if (syn == 0 && parity == 1) {
		w ^= 0x800u;
		put16(page + 248, (uint16_t)w);
		return CL_CORRECTED;
	}
	if (syn != 0 && parity == 0)
		return CL_BROKEN;
	if (syn == 0 || syn > 1995)
		return CL_BROKEN;
	if ((syn & (syn - 1)) == 0) {
		if (syn > 1024)
			return CL_BROKEN;
		w ^= syn;
		put16(page + 248, (uint16_t)w);
		return CL_CORRECTED;
	}
	unsigned lg = 31u - (unsigned)__builtin_clz(syn);
	unsigned idx = syn - 2u - lg;
	page[idx >> 3] ^= (uint8_t)(1u << (idx & 7));
	return CL_CORRECTED;
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	unsigned allff = 1;
	for (unsigned i = 0; i < CL_PAGE; i++)
		if (page[i] != 0xFF) {
			allff = 0;
			break;
		}
	if (allff)
		return CL_BLANK;
	enum cl_fix fix = cl_correct(page);
	if (fix == CL_BROKEN)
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
	uint32_t c = get32(page + 198);
	if (c != crc32_bytes(page, 198))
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
