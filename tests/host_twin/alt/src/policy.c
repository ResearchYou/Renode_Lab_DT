#include "vault.h"

/* The time of the last wrong entry is enough: locked_until is always set, and asked only from five on. */
void policy_boot(struct policy *p, uint32_t wrong, int64_t now_ms)
{
	p->wrong = wrong;
	p->locked_until = now_ms + 30 * 1000;
}

bool policy_locked(const struct policy *p, int64_t now_ms)
{
	return p->wrong > 4 && now_ms < p->locked_until;
}

void policy_wrong(struct policy *p, int64_t now_ms)
{
	policy_boot(p, p->wrong + 1, now_ms);
}

void policy_right(struct policy *p)
{
	p->wrong = 0;
}
