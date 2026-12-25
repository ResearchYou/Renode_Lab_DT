#include "vault.h"
#include "vault_hub.h"

void lock_boot(int64_t now_ms)
{
	/* TODO: find out what happened before the power came on (journal_open, policy_boot). */
	(void)now_ms;
}

void lock_entry(int64_t now_ms)
{
	/* TODO: read slot and digits, decide, answer in HUB_RESULT, keep the journal, drive the bolt. */
	(void)now_ms;
	(void)hub_read(HUB_SLOT);
}

int64_t lock_next_ms(void)
{
	/* TODO: when does the bolt have to close? */
	return LOCK_NEVER;
}

void lock_tick(int64_t now_ms)
{
	/* TODO: close the bolt when its time is up. */
	(void)now_ms;
}
