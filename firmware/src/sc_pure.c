/* Student file (stub): the pure functions. */
#include "sc_pure.h"

bool sc_commutate(uint8_t code, int dir, int *hi, int *lo)
{
	(void)code;
	(void)dir;
	(void)hi;
	(void)lo;
	return false;
}

int32_t sc_rpm(uint32_t period_us, uint32_t since_us)
{
	(void)period_us;
	(void)since_us;
	return 0;
}

int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold)
{
	(void)s;
	(void)target;
	(void)rpm;
	(void)hold;
	return 0;
}

int sc_limit_step(int bound, int32_t ma, int32_t limit_ma)
{
	(void)ma;
	(void)limit_ma;
	return bound;
}

bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us)
{
	(void)now_us;
	(void)last_edge_us;
	(void)limit_us;
	return false;
}