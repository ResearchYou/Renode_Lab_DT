#include "vault.h"

#define FREE_TRIES 5
#define LOCKOUT_MS 30000

void policy_boot(struct policy *p, uint32_t wrong, int64_t now_ms)
{
	p->wrong = wrong;
	p->locked_until = 0;
	/* No clock runs without power: the lock-out starts again in full. */
	if (p->wrong >= FREE_TRIES) {
		p->locked_until = now_ms + LOCKOUT_MS;
	}
}

bool policy_locked(const struct policy *p, int64_t now_ms)
{
	return now_ms < p->locked_until;
}

void policy_wrong(struct policy *p, int64_t now_ms)
{
	p->wrong++;
	if (p->wrong >= FREE_TRIES) {
		p->locked_until = now_ms + LOCKOUT_MS;
	}
}

void policy_right(struct policy *p)
{
	p->wrong = 0;
	p->locked_until = 0;
}
