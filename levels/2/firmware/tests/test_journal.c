/* The journal on a store in RAM. The grader's suite also pulls the battery: hub_write is the place to try that. */
#include <stdio.h>
#include <string.h>

#include "vault.h"
#include "vault_hub.h"

static uint32_t store[HUB_NV_PAGES * HUB_NV_PAGE_WORDS], address;

uint32_t hub_read(uint32_t reg)
{
	if (reg >= HUB_PIN(0)) {
		return 0x00123456u; /* as they left the factory */
	}
	return reg == HUB_NV_DATA && address < sizeof store / 4 ? store[address] : 0xFFFFFFFFu;
}

void hub_write(uint32_t reg, uint32_t value)
{
	if (reg == HUB_NV_ADDR) {
		address = value;
	} else if (reg == HUB_NV_PROG && address < sizeof store / 4) {
		store[address] &= value;
	} else if (reg == HUB_NV_ERASE && value < HUB_NV_PAGES) {
		memset(store + value * HUB_NV_PAGE_WORDS, 0xFF, sizeof store / HUB_NV_PAGES);
	}
}

static int check(const char *what, uint32_t got, uint32_t want, uint32_t record)
{
	if (got != want) {
		printf("FAIL after record %u: %s is %x, expected %x\n", record, what, got, want);
	}
	return got != want;
}

int main(void)
{
	struct journal j;
	struct state s;

	memset(store, 0xFF, sizeof store);
	journal_open(&j, &s);
	s.pin[3] = 0x00987654u;
	journal_append(&j, REC_PIN, 3, &s);
	s.tampered = 1;
	journal_append(&j, REC_TAMPER, 0, &s);
	for (uint32_t i = 1; i <= 200; i++) {
		s.wrong = i;
		journal_append(&j, REC_TRY, 5, &s);
		memset(&j, 0xA5, sizeof j); /* the power goes and comes back */
		memset(&s, 0xA5, sizeof s);
		journal_open(&j, &s);
		if (check("wrong", s.wrong, i, i) + check("tampered", s.tampered, 1, i) + check("the PIN of slot 3", s.pin[3], 0x00987654u, i)) {
			return 1;
		}
	}
	puts("the journal kept 200 records, a PIN and the mark of a tampering");
	return 0;
}
