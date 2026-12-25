/* Another way: each page is searched for its own newest record, and a page is erased when anything is in it. */
#include "vault.h"
#include "vault_hub.h"

#define PER_PAGE 32u

static uint32_t rd(uint32_t rec, uint32_t k)
{
	hub_write(HUB_NV_ADDR, rec * 4 + k);
	return hub_read(HUB_NV_DATA);
}

static uint32_t crc(uint32_t a, uint32_t b, uint32_t c)
{
	uint32_t in[3] = {a, b, c}, r = ~0u;

	for (int i = 0; i < 3; i++) {
		for (int bit = 0; bit < 32; bit++) {
			uint32_t mix = (r ^ in[i] >> bit) & 1u;

			r = r >> 1 ^ (mix ? 0xEDB88320u : 0u);
		}
	}
	return ~r;
}

static bool blank(uint32_t rec)
{
	return (rd(rec, 0) & rd(rec, 1) & rd(rec, 2) & rd(rec, 3)) == ~0u;
}

/* Index of the newest whole record of a page, or -1. */
static int32_t newest(uint32_t page)
{
	for (int32_t r = page * PER_PAGE + PER_PAGE - 1; r >= (int32_t)(page * PER_PAGE); r--) {
		if (!blank(r) && rd(r, 3) == crc(rd(r, 0), rd(r, 1), rd(r, 2))) {
			return r;
		}
	}
	return -1;
}

void journal_open(struct journal *j, uint32_t *wrong)
{
	int32_t a = newest(0), b = newest(1);
	int32_t best = a < 0 || (b >= 0 && rd(b, 0) > rd(a, 0)) ? b : a;

	*wrong = best < 0 ? 0 : rd(best, 1) & 0xFFFF;
	j->seq = best < 0 ? 1 : rd(best, 0) + 1;
	j->mine[0] = best < 0 ? 0 : best / PER_PAGE; /* the page in use      */
	j->mine[1] = PER_PAGE;                       /* its first free place */
	while (j->mine[1] > 0 && blank(j->mine[0] * PER_PAGE + j->mine[1] - 1)) {
		j->mine[1]--;
	}
}

int journal_append(struct journal *j, enum record_type type, uint32_t slot, uint32_t wrong, uint32_t value)
{
	uint32_t head = type << 24 | slot << 16 | (wrong & 0xFFFF), rec;

	if (j->mine[1] == PER_PAGE) {
		j->mine[0] ^= 1;
		j->mine[1] = 0;
		for (rec = 0; rec < PER_PAGE && blank(j->mine[0] * PER_PAGE + rec); rec++) {
		}
		if (rec < PER_PAGE) {
			hub_write(HUB_NV_ERASE, j->mine[0]);
		}
	}
	rec = j->mine[0] * PER_PAGE + j->mine[1]++;
	for (uint32_t k = 0; k < 4; k++) {
		hub_write(HUB_NV_ADDR, rec * 4 + k);
		hub_write(HUB_NV_PROG, k == 0 ? j->seq : k == 1 ? head : k == 2 ? value : crc(j->seq, head, value));
	}
	j->seq++;
	return 0;
}
