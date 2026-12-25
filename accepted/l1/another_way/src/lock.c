#include <zephyr/sys/printk.h>

#include "vault.h"
#include "vault_hub.h"

static struct journal journal;
static struct policy policy;
static int64_t opened_ms;
static bool open;

void lock_boot(int64_t now_ms)
{
	uint32_t wrong;

	journal_open(&journal, &wrong);
	policy_boot(&policy, wrong, now_ms);
	printk("boot: %u wrong entries in a row\n", wrong);
}

void lock_entry(int64_t now_ms)
{
	uint8_t entered[PIN_DIGITS], stored[PIN_DIGITS];
	uint32_t slot, pin;

	if (policy_locked(&policy, now_ms)) {
		hub_write(HUB_RESULT, HUB_LOCKED);
		return;
	}
	slot = hub_read(HUB_SLOT);
	/* Every entry counts as a try before anything is compared, and a right one takes it back. */
	journal_append(&journal, REC_TRY, slot, policy.wrong + 1, 0);
	for (int i = 0; i < PIN_DIGITS; i++) {
		entered[i] = hub_read(HUB_DIGIT(i));
	}
	pin = hub_read(HUB_PIN(slot));
	for (int i = PIN_DIGITS - 1; i >= 0; i--) {
		stored[i] = pin & 0xF;
		pin >>= 4;
	}
	if (!pin_equal(entered, stored)) {
		hub_write(HUB_RESULT, HUB_WRONG);
		policy_wrong(&policy, now_ms);
		return;
	}
	journal_append(&journal, REC_OPEN, slot, 0, 0);
	policy_right(&policy);
	hub_write(HUB_BOLT, 1);
	hub_write(HUB_RESULT, HUB_OPEN);
	open = true;
	opened_ms = now_ms;
}

int64_t lock_next_ms(void)
{
	return open ? opened_ms + 5000 : LOCK_NEVER;
}

void lock_tick(int64_t now_ms)
{
	if (open && now_ms - opened_ms >= 5000) {
		open = false;
		hub_write(HUB_BOLT, 0);
	}
}
