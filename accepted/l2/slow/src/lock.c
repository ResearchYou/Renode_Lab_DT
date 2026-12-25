/* The slowest design we would still call right: it sleeps before it looks at the keypad, trusts nothing it
 * holds in RAM about the store, waits a fixed 20 ms before every answer, and calls a lid open after 20 ms. */
#include <zephyr/kernel.h>

#include "vault.h"
#include "vault_hub.h"

#define BOLT_MS 5000
#define LID_MS 20 /* longer than a bounce of 5 ms, shorter than a tampering of 25 ms */

static struct journal journal;
static struct policy policy;
static struct state state;
static int64_t bolt_closes_ms = LOCK_NEVER, lid_counts_ms = LOCK_NEVER;

void lock_boot(int64_t now_ms)
{
	hub_write(HUB_BOLT, 0);
	journal_open(&journal, &state);
	policy_boot(&policy, state.wrong, now_ms);
}

static bool entry_is_right(uint32_t slot)
{
	uint8_t entered[PIN_DIGITS], stored[PIN_DIGITS];
	uint32_t pin = state.pin[slot];

	/* An empty slot reads as six nibbles of 15, which no digit equals. */
	for (int i = 0; i < PIN_DIGITS; i++) {
		entered[i] = (uint8_t)hub_read(HUB_DIGIT(i));
		stored[i] = (uint8_t)(pin >> (20 - 4 * i) & 0xFu);
	}
	return pin_equal(entered, stored);
}

static void record(enum record_type type, uint32_t slot)
{
	struct state kept;

	journal_open(&journal, &kept);
	journal_append(&journal, type, slot, &state);
}

void lock_entry(int64_t now_ms)
{
	uint32_t slot, new = 0;
	bool change;

	k_msleep(10);
	slot = hub_read(HUB_SLOT);
	change = hub_read(HUB_OP) == HUB_OP_CHANGE;

	if (policy_locked(&policy, now_ms) || (state.tampered && (slot != HUB_MANAGER || change))) {
		hub_write(HUB_RESULT, HUB_LOCKED);
		return;
	}
	if (entry_is_right(slot)) {
		policy_right(&policy);
		state.wrong = 0;
		if (change) {
			for (int i = 0; i < PIN_DIGITS; i++) {
				new = new << 4 | hub_read(HUB_NEW(i));
			}
			state.pin[slot] = new;
			record(REC_PIN, slot);
			k_busy_wait(20000);
			hub_write(HUB_RESULT, HUB_CHANGED);
			return;
		}
		state.tampered = 0;
		record(REC_OPEN, slot);
		k_busy_wait(20000);
		hub_write(HUB_RESULT, HUB_OPEN);
		hub_write(HUB_BOLT, 1);
		bolt_closes_ms = now_ms + BOLT_MS;
	} else {
		policy_wrong(&policy, now_ms);
		state.wrong = policy.wrong;
		/* The answer tells the thief something, so the try is on record before it. */
		record(REC_TRY, slot);
		k_busy_wait(20000);
		hub_write(HUB_RESULT, HUB_WRONG);
	}
}

int64_t lock_next_ms(void)
{
	return lid_counts_ms < bolt_closes_ms ? lid_counts_ms : bolt_closes_ms;
}

void lock_tick(int64_t now_ms)
{
	if (now_ms >= bolt_closes_ms) {
		hub_write(HUB_BOLT, 0);
		bolt_closes_ms = LOCK_NEVER;
	}
	if (now_ms >= lid_counts_ms) {
		lid_counts_ms = LOCK_NEVER;
		if (!state.tampered) {
			state.tampered = 1;
			record(REC_TAMPER, 0);
		}
	}
}

void lock_lid(int64_t now_ms, bool open)
{
	lid_counts_ms = open ? now_ms + LID_MS : LOCK_NEVER;
}
