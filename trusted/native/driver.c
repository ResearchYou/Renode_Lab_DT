/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"
#include "vault.h"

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

static const lk_call calls[] = {{"pin_equal", equal}, {"policy_boot", boot}, {"policy_locked", locked},
				{"policy_wrong", wrong}, {"policy_right", right}};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
