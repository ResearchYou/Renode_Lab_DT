/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"
#include "vault.h"
#include "vault_hub.h"

static struct policy policy;

static void equal(const lk_args *in)
{
	if (lk_len(in, 0) != PIN_DIGITS || lk_len(in, 1) != PIN_DIGITS) lk_die("a PIN has six digits");
	lk_ret_i64(pin_equal(lk_bytes(in, 0), lk_bytes(in, 1)));
}
static void boot(const lk_args *in) { policy_boot(&policy, (uint32_t)lk_int(in, 0), lk_int(in, 1)); }
static void locked(const lk_args *in) { lk_ret_i64(policy_locked(&policy, lk_int(in, 0))); }
static void wrong(const lk_args *in) { policy_wrong(&policy, lk_int(in, 0)); }
static void right(const lk_args *in) { (void)in; policy_right(&policy); }

#if LEVEL == 2
#include <string.h>

/* A store for journal.c. The power goes in the middle of operation `left`; what comes after it is lost. */
static uint32_t store[HUB_NV_PAGES * HUB_NV_PAGE_WORDS], address, erases;
static int64_t left;
static struct journal journal;
static struct state state;

static bool torn(void) { return left > 0 && --left == 0; }

uint32_t hub_read(uint32_t reg)
{
	if (reg >= HUB_PIN(0) && reg <= HUB_PIN(15)) { /* six slots left the factory with a PIN */
		return reg < HUB_PIN(6) ? 0x00123450u + (reg - HUB_PIN(0)) / 4 : HUB_PIN_EMPTY;
	}
	return reg == HUB_NV_DATA && address < sizeof store / 4 ? store[address] : 0xFFFFFFFFu;
}
void hub_write(uint32_t reg, uint32_t value)
{
	if (reg == HUB_NV_ADDR) {
		address = value;
	}
	if (left < 0) {
		return;
	}
	if (reg == HUB_NV_PROG && address < sizeof store / 4) {
		bool half = torn();

		store[address] &= half ? value | 0xFFFF0000u : value;
		left = half ? -1 : left;
	}
	if (reg == HUB_NV_ERASE && value < HUB_NV_PAGES) {
		bool half = torn();

		memset(store + value * HUB_NV_PAGE_WORDS, 0xFF, sizeof store / HUB_NV_PAGES / (half ? 2 : 1));
		left = half ? -1 : left;
		erases++;
	}
}
static void blank(const lk_args *in)
{
	(void)in;
	memset(store, 0xFF, sizeof store);
	erases = 0;
}
static void cut_at(const lk_args *in) { left = lk_int(in, 0); }
static void power(const lk_args *in) { (void)in; lk_ret_i64(left >= 0); }
static void power_on(const lk_args *in)
{
	(void)in;
	left = 0;
	memset(&state, 0xA5, sizeof state);
	memset(&journal, 0xA5, sizeof journal);
	journal_open(&journal, &state);
	lk_ret_i64(state.wrong + (state.tampered ? 1000000 : 0));
}
static void try(uint32_t slot, uint32_t wrong)
{
	state.wrong = wrong;
	journal_append(&journal, REC_TRY, slot, &state);
}
static void append(const lk_args *in) { try(3, (uint32_t)lk_int(in, 0)); }
static void opened(const lk_args *in) /* the lid, or (0) the manager */
{
	state.tampered = lk_int(in, 0) != 0;
	state.wrong = state.tampered ? state.wrong : 0;
	journal_append(&journal, state.tampered ? REC_TAMPER : REC_OPEN, state.tampered ? 0 : HUB_MANAGER, &state);
}
static void change(const lk_args *in)
{
	uint32_t slot = (uint32_t)lk_int(in, 0) % HUB_SLOTS;

	state.wrong = 0;
	state.pin[slot] = (uint32_t)lk_int(in, 1);
	journal_append(&journal, REC_PIN, slot, &state);
}
static void pin_now(const lk_args *in) { lk_ret_i64(state.pin[(uint32_t)lk_int(in, 0) % HUB_SLOTS]); }
static void many(const lk_args *in)
{
	for (int64_t i = 0; i < lk_int(in, 0); i++) {
		try((uint32_t)i & 15u, (uint32_t)(i % 5));
	}
}
static void erased(const lk_args *in) { (void)in; lk_ret_i64(erases); }
#define JOURNAL_CALLS , {"store_blank", blank}, {"cut_at", cut_at}, {"power_is_on", power}, {"journal_open", power_on}, {"journal_append", append}, \
			{"many_appends", many}, {"erases", erased}, {"tampered", opened}, {"pin_change", change}, {"pin_now", pin_now}
#else
#define JOURNAL_CALLS
#endif

static const lk_call calls[] = {{"pin_equal", equal}, {"policy_boot", boot}, {"policy_locked", locked},
				{"policy_wrong", wrong}, {"policy_right", right} JOURNAL_CALLS};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
