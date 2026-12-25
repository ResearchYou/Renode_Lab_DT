/* The journal in two pages. The page that holds the newest record is never erased: a full page is left as
 * it is, the other one is erased and written, and a cut in between leaves the old record in force. */
#include "vault.h"
#include "vault_hub.h"

#define RECORDS 64u
#define PAGE_RECORDS 32u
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

/* Reads record i. Says whether the place is untouched since the erase. */
static bool record_read(uint32_t i, uint32_t w[WORDS])
{
	uint32_t used = 0;

	for (uint32_t k = 0; k < WORDS; k++) {
		w[k] = word_read(i * WORDS + k);
		used |= w[k] ^ ERASED;
	}
	return used == 0;
}

void journal_open(struct journal *j, uint32_t *wrong)
{
	uint32_t w[WORDS];

	j->next = 0;
	j->seq = 0;
	*wrong = 0;
	for (uint32_t i = 0; i < RECORDS; i++) {
		if (!record_read(i, w) && w[3] == crc32(w, 3) && w[0] >= j->seq) {
			j->seq = w[0] + 1;
			j->next = i + 1;
			*wrong = w[1] & 0xFFFFu;
		}
	}
	/* What was torn after the newest record is not used again before the next erase. */
	while (j->next % PAGE_RECORDS != 0 && !record_read(j->next, w)) {
		j->next++;
	}
}

int journal_append(struct journal *j, enum record_type type, uint32_t slot, uint32_t wrong, uint32_t value)
{
	uint32_t w[WORDS] = {j->seq, (uint32_t)type << 24 | slot << 16 | (wrong & 0xFFFFu), value, 0};

	if (j->next % PAGE_RECORDS == 0) {
		/* Also when the page looks empty: a cut may have stopped its last erase half way. */
		j->next %= RECORDS;
		hub_write(HUB_NV_ERASE, j->next / PAGE_RECORDS);
	}
	w[3] = crc32(w, 3);
	for (uint32_t k = 0; k < WORDS; k++) {
		word_program(j->next * WORDS + k, w[k]);
	}
	j->next++;
	j->seq++;
	return 0;
}
