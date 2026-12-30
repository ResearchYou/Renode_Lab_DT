/* The journal, mirrored: every record is written to both pages. When they are full, one page is rewritten and
 * then the other, so that one of them is always whole. A page begins with the event that opened it, written
 * after the copies of all changed PINs. */
#include "vault.h"

#define PAGE_RECORDS 32u
#define WORDS 4u
#define ERASED 0xFFFFFFFFu
#define TAMPERED 0x8000u

static uint32_t word_read(uint32_t address)
{
	hub_write(HUB_NV_ADDR, address);
	return hub_read(HUB_NV_DATA);
}

static void word_program(uint32_t address, uint32_t value)
{
	hub_write(HUB_NV_ADDR, address);
	hub_write(HUB_NV_PROG, value);
}

static uint32_t crc32(const uint32_t *words, uint32_t count)
{
	uint32_t crc = 0xFFFFFFFFu;

	for (uint32_t i = 0; i < count; i++) {
		crc ^= words[i];
		for (int bit = 0; bit < 32; bit++) {
			crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
		}
	}
	return ~crc;
}

enum place { FREE, TORN, WHOLE };

static enum place record_read(uint32_t i, uint32_t w[WORDS])
{
	uint32_t used = 0;

	for (uint32_t k = 0; k < WORDS; k++) {
		w[k] = word_read(i * WORDS + k);
		used |= w[k] ^ ERASED;
	}
	if (used == 0) {
		return FREE;
	}
	return w[3] == crc32(w, 3) ? WHOLE : TORN;
}

static void record_write(struct journal *j, uint32_t i, enum record_type type, uint32_t slot, const struct state *s)
{
	uint32_t w[WORDS] = {j->seq++, (uint32_t)type << 24 | slot << 16 | (s->tampered ? TAMPERED : 0) | s->wrong,
			     s->pin[slot]};

	w[3] = crc32(w, 3);
	for (uint32_t k = 0; k < WORDS; k++) {
		word_program(i * WORDS + k, w[k]);
	}
}

static uint32_t lag; /* the page to erase first */

static int has_seq(uint32_t p, uint32_t seq)
{
	uint32_t w[WORDS], v[WORDS];
	if (record_read(p * PAGE_RECORDS, v) != WHOLE) {
		return 0;
	}
	for (uint32_t i = 0; i < PAGE_RECORDS; i++) {
		if (record_read(p * PAGE_RECORDS + i, w) == WHOLE && w[0] == seq) {
			return 1;
		}
	}
	return 0;
}

void journal_open(struct journal *j, struct state *s)
{
	uint32_t w[WORDS], valid[2], top = 0, missing[2] = {0, 0}, used = 0;

	*s = (struct state){0};
	for (uint32_t slot = 0; slot < HUB_SLOTS; slot++) {
		s->pin[slot] = hub_read(HUB_PIN(slot));
	}
	j->seq = 0;
	j->next = 0;
	for (uint32_t p = 0; p < 2; p++) {
		valid[p] = record_read(p * PAGE_RECORDS, w) == WHOLE;
	}
	for (uint32_t p = 0; p < 2; p++) {
		for (uint32_t i = 0; i < PAGE_RECORDS; i++) {
			enum place found = record_read(p * PAGE_RECORDS + i, w);
			if (found != FREE && valid[p] && i + 1 > used) {
				used = i + 1;
			}
			if (found == WHOLE && valid[p] && w[0] + 1 > top) {
				top = w[0] + 1;
			}
		}
	}
	if (top == 0) {
		lag = 0;
		return;
	}
	/* apply the records of both pages in the order of their numbers */
	for (uint32_t q = top > 200 ? top - 200 : 0; q < top; q++) {
		int found = 0;
		for (uint32_t p = 0; p < 2; p++) {
			for (uint32_t i = 0; i < PAGE_RECORDS && valid[p] && !found; i++) {
				if (record_read(p * PAGE_RECORDS + i, w) == WHOLE && w[0] == q) {
					found = 1;
					s->wrong = w[1] & (TAMPERED - 1);
					s->tampered = (w[1] & TAMPERED) != 0;
					s->pin[w[1] >> 16 & 0xFu] = w[2];
				}
			}
		}
		if (found) {
			for (uint32_t p = 0; p < 2; p++) {
				missing[p] += !has_seq(p, q);
			}
		}
	}
	j->seq = top;
	j->next = used;
	lag = missing[1] > missing[0] ? 1 : 0;
}

static void compact(struct journal *j, uint32_t page, enum record_type type, uint32_t slot, const struct state *s)
{
	uint32_t n = 1;

	hub_write(HUB_NV_ERASE, page);
	for (uint32_t k = 0; k < HUB_SLOTS; k++) {
		if (k != slot && s->pin[k] != hub_read(HUB_PIN(k))) {
			record_write(j, page * PAGE_RECORDS + n++, REC_COPY, k, s);
		}
	}
	record_write(j, page * PAGE_RECORDS, type, slot, s);
	j->next = n;
}

int journal_append(struct journal *j, enum record_type type, uint32_t slot, const struct state *s)
{
	if (j->next == 0 || j->next >= PAGE_RECORDS) {
		uint32_t seq = j->seq;
		compact(j, lag, type, slot, s);
		j->seq = seq;
		compact(j, lag ^ 1u, type, slot, s);
		lag = 0;
		return 0;
	}
	uint32_t seq = j->seq;
	record_write(j, j->next, type, slot, s);
	j->seq = seq;
	record_write(j, PAGE_RECORDS + j->next, type, slot, s);
	j->next++;
	return 0;
}
