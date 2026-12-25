#include <zephyr/sys/printk.h>

#include "vault.h"

static struct journal journal;
static struct policy policy;
static struct state now; /* as the journal has it */
static int64_t opened_ms, lid_ms;
static bool open, lid;

void lock_boot(int64_t now_ms)
{
	journal_open(&journal, &now);
	policy_boot(&policy, now.wrong, now_ms);
	printk("boot: %u wrong entries in a row\n", now.wrong);
}

/* Six digits from a register and the five after it. */
static void digits(uint32_t reg, uint8_t to[PIN_DIGITS])
{
	for (int i = 0; i < PIN_DIGITS; i++) {
		to[i] = hub_read(reg + 4 * i);
	}
}

void lock_entry(int64_t now_ms)
{
	uint8_t entered[PIN_DIGITS], stored[PIN_DIGITS];
	uint32_t slot = hub_read(HUB_SLOT), op = hub_read(HUB_OP), pin = now.pin[slot];

	if (policy_locked(&policy, now_ms) || (now.tampered && !(slot == HUB_MANAGER && op == HUB_OP_OPEN))) {
		hub_write(HUB_RESULT, HUB_LOCKED);
		return;
	}
	/* Every entry counts as a try before anything is compared, and a right one takes it back. */
	now.wrong = policy.wrong + 1;
	journal_append(&journal, REC_TRY, slot, &now);
	digits(HUB_DIGIT(0), entered);
	for (int i = PIN_DIGITS - 1; i >= 0; i--) {
		stored[i] = pin & 0xF;
		pin >>= 4;
	}
	if (!pin_equal(entered, stored)) {
		hub_write(HUB_RESULT, HUB_WRONG);
		policy_wrong(&policy, now_ms);
		return;
	}
	policy_right(&policy);
	now.wrong = 0;
	if (op == HUB_OP_CHANGE) {
		digits(HUB_NEW(0), entered);
		for (int i = 0; i < PIN_DIGITS; i++) {
			pin = pin << 4 | entered[i];
		}
		now.pin[slot] = pin;
		journal_append(&journal, REC_PIN, slot, &now);
		hub_write(HUB_RESULT, HUB_CHANGED);
		return;
	}
	now.tampered = 0;
	journal_append(&journal, REC_OPEN, slot, &now);
	hub_write(HUB_BOLT, 1);
	hub_write(HUB_RESULT, HUB_OPEN);
	open = true;
	opened_ms = now_ms;
}

int64_t lock_next_ms(void)
{
	int64_t bolt = open ? opened_ms + 5000 : LOCK_NEVER, tamper = lid ? lid_ms + 20 : LOCK_NEVER;

	return bolt < tamper ? bolt : tamper;
}

static void tampered(void)
{
	lid = false;
	if (!now.tampered) {
		now.tampered = 1;
		journal_append(&journal, REC_TAMPER, 0, &now);
	}
}

void lock_tick(int64_t now_ms)
{
	if (open && now_ms - opened_ms >= 5000) {
		open = false;
		hub_write(HUB_BOLT, 0);
	}
	if (lid && now_ms - lid_ms >= 20) {
		tampered();
	}
}

void lock_lid(int64_t now_ms, bool is_open)
{
	if (is_open) {
		lid_ms = now_ms;
	} else if (lid && now_ms - lid_ms >= 20) {
		tampered();
	}
	lid = is_open;
}
