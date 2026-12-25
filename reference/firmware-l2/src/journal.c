/* The journal in two pages. Every record carries the whole state but the other slots' PINs. A page begins with
 * the event that opened it, written after the copies of all changed PINs, so a page whose first record counts
 * knows everything, and until then the other page is in force. */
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

void journal_open(struct journal *j, struct state *s)
{
	uint32_t w[WORDS], page = 0;

	*s = (struct state){0};
	for (uint32_t slot = 0; slot < HUB_SLOTS; slot++) {
		s->pin[slot] = hub_read(HUB_PIN(slot));
	}
	j->seq = 0;
	j->next = 0; /* a page's first place: the next record opens that page */
	for (uint32_t p = 0; p < HUB_NV_PAGES; p++) {
		if (record_read(p * PAGE_RECORDS, w) == WHOLE && w[0] >= j->seq) {
			page = p;
			j->seq = w[0] + 1;
		}
	}
	if (j->seq == 0) {
		return;
	}
	for (uint32_t i = page * PAGE_RECORDS; i < (page + 1) * PAGE_RECORDS; i++) {
		enum place found = record_read(i, w);

		if (found != FREE) {
			j->next = i + 1; /* what is torn is not used again before the next erase */
		}
		if (found == WHOLE) {
			j->seq = w[0] >= j->seq ? w[0] + 1 : j->seq;
			s->wrong = w[1] & (TAMPERED - 1);
			s->tampered = (w[1] & TAMPERED) != 0;
			s->pin[w[1] >> 16 & 0xFu] = w[2];
		}
	}
}

int journal_append(struct journal *j, enum record_type type, uint32_t slot, const struct state *s)
{
	uint32_t first = j->next % (HUB_NV_PAGES * PAGE_RECORDS);

	if (first % PAGE_RECORDS != 0) {
		record_write(j, j->next++, type, slot, s);
		return 0;
	}
	/* Also when the page looks empty: a cut may have stopped its last erase half way. */
	hub_write(HUB_NV_ERASE, first / PAGE_RECORDS);
	j->next = first + 1;
	for (uint32_t k = 0; k < HUB_SLOTS; k++) {
		if (k != slot && s->pin[k] != hub_read(HUB_PIN(k))) {
			record_write(j, j->next++, REC_COPY, k, s);
		}
	}
	record_write(j, first, type, slot, s);
	return 0;
}
