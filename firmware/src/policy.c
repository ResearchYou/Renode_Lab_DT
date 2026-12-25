#include "vault.h"

/* TODO: the lock-out rules (problem.md, section 5, "Lock-out" and "Battery"). No registers in here: the
 * tests on the host call these four functions with times of their own. */

void policy_boot(struct policy *p, uint32_t wrong, int64_t now_ms)
{
	(void)wrong;
	(void)now_ms;
	p->wrong = 0;
	p->locked_until = 0;
}

bool policy_locked(const struct policy *p, int64_t now_ms)
{
	(void)p;
	(void)now_ms;
	return false;
}

void policy_wrong(struct policy *p, int64_t now_ms)
{
	(void)p;
	(void)now_ms;
}

void policy_right(struct policy *p)
{
	(void)p;
}
