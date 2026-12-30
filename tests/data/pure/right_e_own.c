/* CargoLog pure functions, design (e): direct syndrome, CRC and parity cross-check; a flipped check bit is reported and left. */
#include "cl_pure.h"

static uint32_t crc_update(uint32_t c, uint8_t b)
{
	c ^= b;
	for (int k = 0; k < 8; k++)
		c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
	return c;
}

static uint32_t crc32_bytes(const uint8_t *p, unsigned n)
{
	uint32_t c = 0xFFFFFFFFu;
	for (unsigned i = 0; i < n; i++)
		c = crc_update(c, p[i]);
	return ~c;
}

static unsigned data_pos(unsigned i)
{
	/* the (i+1)-th position that is no power of two */
	unsigned pos = 2;
	for (unsigned seen = 0; seen <= i; pos++) {
		if ((pos & (pos - 1)) != 0) {
			if (seen == i)
				return pos;
			seen++;
		}
	}
	return 0;
}

static unsigned pos_to_bit(unsigned pos)
{
	unsigned lg = 0, t = pos;
	while (t > 1) {
		t >>= 1;
		lg++;
	}
	return pos - 2u - lg;
}

uint16_t cl_code(const uint8_t prot[248])
{
	unsigned chk = 0, ones = 0;
	for (unsigned i = 0; i < 1984; i++)
		if (prot[i >> 3] & (1u << (i & 7))) {
			chk ^= data_pos(i);
			ones++;
		}
	unsigned par = (ones ^ (unsigned)__builtin_popcount(chk)) & 1u;
	return (uint16_t)(0xF000u | (par << 11) | chk);
}

static void put_le(uint8_t *p, uint32_t v, unsigned n)
{
	for (unsigned i = 0; i < n; i++)
		p[i] = (uint8_t)(v >> (8 * i));
}

static uint32_t get_le(const uint8_t *p, unsigned n)
{
	uint32_t v = 0;
	for (unsigned i = 0; i < n; i++)
		v |= (uint32_t)p[i] << (8 * i);
	return v;
}

void cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq,
	     const uint8_t data[CL_DATA])
{
	put_le(page, lpn, 2);
	put_le(page + 2, seq, 4);
	for (unsigned i = 0; i < CL_DATA; i++)
		page[6 + i] = data[i];
	put_le(page + 198, crc32_bytes(page, 198), 4);
	for (unsigned i = 202; i < 248; i++)
		page[i] = 0xFF;
	put_le(page + 248, cl_code(page), 2);
	for (unsigned i = 250; i < CL_PAGE; i++)
		page[i] = 0xFF;
}

enum cl_fix cl_correct(uint8_t page[CL_PAGE])
{
	unsigned w = (unsigned)get_le(page + 248, 2);
	unsigned syn = 0, ones = 0;
	for (unsigned i = 0; i < 1984; i++)
		if (page[i >> 3] & (1u << (i & 7))) {
			syn ^= data_pos(i);
			ones++;
		}
	for (unsigned k = 0; k < 11; k++)
		if (w & (1u << k)) {
			syn ^= 1u << k;
			ones++;
		}
	if (w & 0x800u)
		ones++;
	if ((w & 0xF000u) != 0xF000u)
		return CL_BROKEN;
	unsigned par = ones & 1u;
	if (syn == 0 && par == 0)
		return CL_CLEAN;
	if (syn == 0)
		return CL_CORRECTED;
	if (par == 0)
		return CL_BROKEN;
	if ((syn & (syn - 1)) == 0) {
		if (syn > 1024)
			return CL_BROKEN;
		return CL_CORRECTED;
	}
	if (syn > 1995)
		return CL_BROKEN;
	unsigned di = pos_to_bit(syn);
	page[di >> 3] ^= (uint8_t)(1u << (di & 7));
	return CL_CORRECTED;
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	unsigned i = 0;
	while (i < CL_PAGE && page[i] == 0xFF)
		i++;
	if (i == CL_PAGE)
		return CL_BLANK;
	enum cl_fix fix = cl_correct(page);
	if (fix == CL_BROKEN)
		return CL_BAD;
	for (unsigned j = 202; j < 248; j++)
		if (page[j] != 0xFF)
			return CL_BAD;
	if ((get_le(page + 248, 2) & 0xF000u) != 0xF000u)
		return CL_BAD;
	uint16_t lp = (uint16_t)get_le(page, 2);
	if (lp >= CL_LPNS)
		return CL_BAD;
	if (get_le(page + 198, 4) != crc32_bytes(page, 198))
		return CL_BAD;
	if (lpn)
		*lpn = lp;
	if (seq)
		*seq = get_le(page + 2, 4);
	return CL_GOOD;
}

bool cl_newer(uint32_t seq, bool have, uint32_t have_seq)
{
	if (!have)
		return true;
	return seq > have_seq;
}
