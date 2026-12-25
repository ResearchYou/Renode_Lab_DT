/* The journal on a store in RAM. The grader's suite also pulls the battery: hub_write is the place to try that. */
#include <stdio.h>
#include <string.h>

#include "vault.h"
#include "vault_hub.h"

static uint32_t store[HUB_NV_PAGES * HUB_NV_PAGE_WORDS], address;

uint32_t hub_read(uint32_t reg)
{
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

int main(void)
{
	struct journal j;
	uint32_t wrong;

	memset(store, 0xFF, sizeof store);
	journal_open(&j, &wrong);
	for (uint32_t i = 1; i <= 200; i++) {
		journal_append(&j, REC_TRY, 3, i, 0);
		memset(&j, 0xA5, sizeof j); /* the power goes and comes back */
		journal_open(&j, &wrong);
		if (wrong != i) {
			printf("FAIL after record %u the journal says %u\n", i, wrong);
			return 1;
		}
	}
	puts("the journal kept 200 records");
	return 0;
}
