/* The slowest design we would still call right: it sleeps before it looks at the keypad, trusts nothing it
 * holds in RAM about the store, and waits a fixed 20 ms before every answer. */
#include <zephyr/kernel.h>

#include "vault.h"
#include "vault_hub.h"

#define BOLT_MS 5000

static struct journal journal;
static struct policy policy;
static int64_t bolt_closes_ms = LOCK_NEVER;

void lock_boot(int64_t now_ms)
{
	uint32_t wrong;

	hub_write(HUB_BOLT, 0);
	journal_open(&journal, &wrong);
	policy_boot(&policy, wrong, now_ms);
}

static bool entry_is_right(uint32_t slot)
{
	uint8_t entered[PIN_DIGITS], stored[PIN_DIGITS];
	uint32_t pin = hub_read(HUB_PIN(slot));

	/* An empty slot reads as six nibbles of 15, which no digit equals. */
	for (int i = 0; i < PIN_DIGITS; i++) {
		entered[i] = (uint8_t)hub_read(HUB_DIGIT(i));
		stored[i] = (uint8_t)(pin >> (20 - 4 * i) & 0xFu);
	}
	return pin_equal(entered, stored);
}

void lock_entry(int64_t now_ms)
{
	uint32_t slot, wrong;

	k_msleep(10);
	slot = hub_read(HUB_SLOT);

	if (policy_locked(&policy, now_ms)) {
		hub_write(HUB_RESULT, HUB_LOCKED);
		return;
	}
	if (entry_is_right(slot)) {
		policy_right(&policy);
		journal_open(&journal, &wrong);
		journal_append(&journal, REC_OPEN, slot, 0, 0);
		k_busy_wait(20000);
		hub_write(HUB_RESULT, HUB_OPEN);
		hub_write(HUB_BOLT, 1);
		bolt_closes_ms = now_ms + BOLT_MS;
	} else {
		policy_wrong(&policy, now_ms);
		/* The answer tells the thief something, so the try is on record before it. */
		journal_open(&journal, &wrong);
		journal_append(&journal, REC_TRY, slot, policy.wrong, 0);
		k_busy_wait(20000);
		hub_write(HUB_RESULT, HUB_WRONG);
	}
}

int64_t lock_next_ms(void)
{
	return bolt_closes_ms;
}

void lock_tick(int64_t now_ms)
{
	if (now_ms >= bolt_closes_ms) {
		hub_write(HUB_BOLT, 0);
		bolt_closes_ms = LOCK_NEVER;
	}
}
