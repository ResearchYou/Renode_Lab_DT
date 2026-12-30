/* CargoLog pure functions, design (b): position table made once, CRC table. */
#include "cl_pure.h"

static uint16_t pos_of_bit[1984];
static int16_t bit_of_pos[1996];
static uint32_t crc_tab[256];
static int tables_ready;

static void init_tables(void)
{
	if (tables_ready)
		return;
	unsigned di = 0;
	for (unsigned i = 0; i < 1996; i++)
		bit_of_pos[i] = -1;
	for (unsigned pos = 1; pos <= 1995; pos++) {
		if ((pos & (pos - 1)) == 0)
			continue;
		pos_of_bit[di] = (uint16_t)pos;
		bit_of_pos[pos] = (int16_t)di;
		di++;
	}
	for (unsigned i = 0; i < 256; i++) {
		uint32_t c = (uint32_t)i;
		for (unsigned k = 0; k < 8; k++)
			c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
		crc_tab[i] = c;
	}
	tables_ready = 1;
}

static uint32_t crc32_bytes(const uint8_t *p, unsigned n)
{
	uint32_t c = 0xFFFFFFFFu;
	for (unsigned i = 0; i < n; i++)
		c = crc_tab[(c ^ p[i]) & 0xFFu] ^ (c >> 8);
	return ~c;
}

uint16_t cl_code(const uint8_t prot[248])
{
	init_tables();
	unsigned check = 0, ones = 0;
	for (unsigned i = 0; i < 1984; i++) {
		if (!(prot[i >> 3] & (1u << (i & 7))))
			continue;
		check ^= pos_of_bit[i];
		ones++;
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
	init_tables();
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
	init_tables();
	unsigned w = (unsigned)page[248] | ((unsigned)page[249] << 8);
	unsigned syn = 0, ones = 0;
	for (unsigned i = 0; i < 1984; i++)
		if (page[i >> 3] & (1u << (i & 7))) {
			syn ^= pos_of_bit[i];
			ones++;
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
	if (syn == 0) {
		if (parity == 0)
			return CL_CLEAN;
		put16(page + 248, (uint16_t)(w ^ 0x800u));
		return CL_CORRECTED;
	}
	if (parity == 0)
		return CL_BROKEN;
	if (syn > 1024 && (syn & (syn - 1)) == 0)
		return CL_BROKEN;
	if ((syn & (syn - 1)) == 0) {
		put16(page + 248, (uint16_t)(w ^ syn));
		return CL_CORRECTED;
	}
	if (syn > 1995)
		return CL_BROKEN;
	int di = bit_of_pos[syn];
	if (di < 0)
		return CL_BROKEN;
	page[(unsigned)di >> 3] ^= (uint8_t)(1u << ((unsigned)di & 7));
	return CL_CORRECTED;
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	init_tables();
	unsigned ff = 1;
	for (unsigned i = 0; i < CL_PAGE; i++)
		ff &= page[i] == 0xFF;
	if (ff)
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
