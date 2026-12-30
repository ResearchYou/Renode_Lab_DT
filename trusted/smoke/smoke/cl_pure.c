/* CargoLog smoke firmware: the pure functions.  CL_BITWISE: the code bit by bit (measurement),
 * otherwise word-wise with one mask table a check bit. */
#include <string.h>

#include "cl_pure.h"

#define PROT 248
#define WORDS (PROT / 4)

static uint32_t parity32(uint32_t x)
{
	return (uint32_t)__builtin_parity(x);
}

/* Bits 0..10: XOR of the positions of the set bits.  *ones: parity of the set data bits. */
static uint16_t syndrome(const uint8_t *prot, uint32_t *ones)
{
#ifdef CL_BITWISE
	uint32_t s = 0, odd = 0, pos = 2;

	for (int i = 0; i < PROT * 8; i++) {
		do {
			pos++;
		} while ((pos & (pos - 1)) == 0);
		if ((prot[i / 8] >> (i % 8)) & 1) {
			s ^= pos;
			odd ^= 1;
		}
	}
	*ones = odd;
	return (uint16_t)s;
#else
	static uint32_t mask[11][WORDS];
	static bool built;
	uint32_t acc[11] = {0}, all = 0, s = 0;

	if (!built) {
		uint32_t pos = 2;

		for (int i = 0; i < PROT * 8; i++) {
			do {
				pos++;
			} while ((pos & (pos - 1)) == 0);
			for (int k = 0; k < 11; k++) {
				if ((pos >> k) & 1) {
					mask[k][i / 32] |= 1u << (i % 32);
				}
			}
		}
		built = true;
	}
	for (int w = 0; w < WORDS; w++) {
		uint32_t v;

		memcpy(&v, prot + 4 * w, 4);
		all ^= v;
		for (int k = 0; k < 11; k++) {
			acc[k] ^= v & mask[k][w];
		}
	}
	for (int k = 0; k < 11; k++) {
		s |= parity32(acc[k]) << k;
	}
	*ones = parity32(all);
	return (uint16_t)s;
#endif
}

uint16_t cl_code(const uint8_t prot[248])
{
	uint32_t ones;
	uint32_t s = syndrome(prot, &ones);
	uint32_t p = ones ^ parity32(s);

	return (uint16_t)(0xf000 | (p << 11) | s);
}

enum cl_fix cl_correct(uint8_t page[CL_PAGE])
{
	uint32_t word = page[PROT] | ((uint32_t)page[PROT + 1] << 8);
	uint32_t stored = word & 0x7ff;
	uint32_t ones;
	uint32_t s = syndrome(page, &ones) ^ stored;
	uint32_t p = ones ^ parity32(stored) ^ ((word >> 11) & 1);
	uint32_t pos = 2;

	if (!p) {
		return s ? CL_BROKEN : CL_CLEAN;
	}
	if ((s & (s - 1)) == 0) {
		return CL_CORRECTED; /* a check bit or the parity bit: the data is right */
	}
	for (int i = 0; i < PROT * 8; i++) {
		do {
			pos++;
		} while ((pos & (pos - 1)) == 0);
		if (pos == s) {
			page[i / 8] ^= (uint8_t)(1u << (i % 8));
			return CL_CORRECTED;
		}
	}
	return CL_BROKEN;
}

static uint32_t crc32_ieee_bytes(const uint8_t *p, int n)
{
	static const uint32_t t[16] = {
		0x00000000, 0x1db71064, 0x3b6e20c8, 0x26d930ac, 0x76dc4190, 0x6b6b51f4,
		0x4db26158, 0x5005713c, 0xedb88320, 0xf00f9344, 0xd6d6a3e8, 0xcb61b38c,
		0x9b64c2b0, 0x86d3d2d4, 0xa00ae278, 0xbdbdf21c,
	};
	uint32_t c = 0xffffffff;

	while (n--) {
		c ^= *p++;
		c = (c >> 4) ^ t[c & 15];
		c = (c >> 4) ^ t[c & 15];
	}
	return ~c;
}

static void put32(uint8_t *p, uint32_t v)
{
	for (int i = 0; i < 4; i++) {
		p[i] = (uint8_t)(v >> (8 * i));
	}
}

static uint32_t get32(const uint8_t *p)
{
	return p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

void cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq, const uint8_t data[CL_DATA])
{
	uint16_t code;

	memset(page, 0xff, CL_PAGE);
	page[0] = (uint8_t)lpn;
	page[1] = (uint8_t)(lpn >> 8);
	put32(page + 2, seq);
	memcpy(page + 6, data, CL_DATA);
	put32(page + 198, crc32_ieee_bytes(page, 198));
	code = cl_code(page);
	page[PROT] = (uint8_t)code;
	page[PROT + 1] = (uint8_t)(code >> 8);
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	int i = 0;
	uint16_t n;

	while (i < CL_PAGE && page[i] == 0xff) {
		i++;
	}
	if (i == CL_PAGE) {
		return CL_BLANK;
	}
	if (cl_correct(page) == CL_BROKEN) {
		return CL_BAD;
	}
	n = (uint16_t)(page[0] | (page[1] << 8));
	if (n >= CL_LPNS || crc32_ieee_bytes(page, 198) != get32(page + 198)) {
		return CL_BAD;
	}
	*lpn = n;
	*seq = get32(page + 2);
	return CL_GOOD;
}

bool cl_newer(uint32_t seq, bool have, uint32_t have_seq)
{
	return !have || seq > have_seq;
}
