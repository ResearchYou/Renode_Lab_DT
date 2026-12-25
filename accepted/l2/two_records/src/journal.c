/* Another way: a page starts with copies of what must be kept and a seal that says how the count stood. A page
 * without its seal does not exist. After the seal come the events, each with what it changes. */
#include "vault.h"

#define PER_PAGE 32u
#define SEAL (REC_COPY << 24)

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

static bool whole(uint32_t rec)
{
	return !blank(rec) && rd(rec, 3) == crc(rd(rec, 0), rd(rec, 1), rd(rec, 2));
}

/* mine[0]: the page in use, mine[1]: its first free place */
static void put(struct journal *j, uint32_t head, uint32_t value)
{
	uint32_t rec = j->mine[0] * PER_PAGE + j->mine[1]++;
	uint32_t w[4] = {j->seq, head, value, crc(j->seq, head, value)};

	for (uint32_t k = 0; k < 4; k++) {
		hub_write(HUB_NV_ADDR, rec * 4 + k);
		hub_write(HUB_NV_PROG, w[k]);
	}
	j->seq++;
}

/* The place of a page's seal, or PER_PAGE. */
static uint32_t seal(uint32_t page)
{
	uint32_t i = 0;

	while (i < PER_PAGE && !(whole(page * PER_PAGE + i) && (rd(page * PER_PAGE + i, 1) & 0xFF000000u) == SEAL)) {
		i++;
	}
	return i;
}

void journal_open(struct journal *j, struct state *s)
{
	uint32_t at[2] = {seal(0), seal(1)}, page;

	for (uint32_t k = 0; k < HUB_SLOTS; k++) {
		s->pin[k] = hub_read(HUB_PIN(k));
	}
	s->wrong = s->tampered = 0;
	j->seq = 1;
	j->mine[0] = 1;
	j->mine[1] = PER_PAGE;
	if (at[0] == PER_PAGE && at[1] == PER_PAGE) {
		return;
	}
	page = at[0] == PER_PAGE ? 1 : at[1] == PER_PAGE ? 0 : rd(PER_PAGE + at[1], 0) > rd(at[0], 0);
	j->mine[0] = page;
	while (blank(page * PER_PAGE + j->mine[1] - 1)) {
		j->mine[1]--;
	}
	for (uint32_t i = page * PER_PAGE; i < page * PER_PAGE + j->mine[1]; i++) {
		uint32_t head = rd(i, 1), type = head >> 24;

		if (!whole(i)) {
			continue;
		}
		j->seq = rd(i, 0) + 1;
		s->wrong = head & 0xFFFF;
		if (type == REC_PIN) {
			s->pin[head >> 16 & 15] = rd(i, 2);
		} else if (type == REC_TAMPER) {
			s->tampered = 1;
		} else if (type == REC_COPY) {
			s->tampered = rd(i, 2);
		} else if (type == REC_OPEN && (head >> 16 & 15) == HUB_MANAGER) {
			s->tampered = 0;
		}
	}
}

int journal_append(struct journal *j, enum record_type type, uint32_t slot, const struct state *s)
{
	uint32_t event = type << 24 | slot << 16 | (s->wrong & 0xFFFF);

	if (j->mine[1] == PER_PAGE) {
		struct journal old = *j;
		struct state before; /* the seal must not say more than the store did */

		journal_open(&old, &before);
		j->mine[0] ^= 1;
		j->mine[1] = 0;
		hub_write(HUB_NV_ERASE, j->mine[0]);
		for (uint32_t k = 0; k < HUB_SLOTS; k++) {
			if (before.pin[k] != hub_read(HUB_PIN(k))) {
				put(j, REC_PIN << 24 | k << 16 | before.wrong, before.pin[k]);
			}
		}
		put(j, SEAL | before.wrong, before.tampered);
	}
	put(j, event, type == REC_PIN ? s->pin[slot] : 0);
	return 0;
}
