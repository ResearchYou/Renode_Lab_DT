/* The journal of level 1, on the store of level 2: it works until 64 records are written. Yours to change. */
#include "vault.h"
#include "vault_hub.h"

#define RECORDS 64u
#define WORDS 4u
#define ERASED 0xFFFFFFFFu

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

void journal_open(struct journal *j, struct state *s)
{
	j->next = 0;
	j->seq = 0;
	s->wrong = 0;
	s->tampered = 0; /* TODO, level 2: nothing brings it back yet */
	for (uint32_t slot = 0; slot < HUB_SLOTS; slot++) {
		s->pin[slot] = hub_read(HUB_PIN(slot));
	}
	for (uint32_t i = 0; i < RECORDS; i++) {
		uint32_t w[WORDS], used = 0;

		for (uint32_t k = 0; k < WORDS; k++) {
			w[k] = word_read(i * WORDS + k);
			used |= w[k] ^ ERASED;
		}
		if (used == 0) {
			return;
		}
		j->next = i + 1;
		if (w[3] == crc32(w, 3)) {
			j->seq = w[0] + 1;
			s->wrong = w[1] & 0xFFFFu;
		}
	}
}

int journal_append(struct journal *j, enum record_type type, uint32_t slot, const struct state *s)
{
	uint32_t w[WORDS] = {j->seq, (uint32_t)type << 24 | slot << 16 | (s->wrong & 0xFFFFu), 0, 0};

	if (j->next >= RECORDS) {
		return -1;
	}
	w[3] = crc32(w, 3);
	for (uint32_t k = 0; k < WORDS; k++) {
		word_program(j->next * WORDS + k, w[k]);
	}
	j->next++;
	j->seq++;
	return 0;
}
