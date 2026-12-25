/* One exchange with the master: Sync, Follow_Up, Delay_Req, Delay_Resp, in that order. */
#include <string.h>

#include "gridsync.h"

void exchange_start(struct exchange *x, const uint8_t own[PTP_ID_LEN], const uint8_t master[PTP_ID_LEN])
{
	/* TODO (identities): forget everything and remember who you are and whom you follow. */
	(void)x;
	(void)own;
	(void)master;
}

bool exchange_rx(struct exchange *x, const struct ptp_msg *msg, uint64_t rx_ns)
{
	/* TODO (matching messages): keep what belongs to the running exchange, ignore the rest
	 * (problem.md, section 4). true: the time for a Delay_Req is now. */
	(void)x;
	(void)msg;
	(void)rx_ns;
	return false;
}

void exchange_sent(struct exchange *x, uint16_t seq, uint64_t t3_ns)
{
	/* TODO: the Delay_Req with this sequence id left at t3_ns. */
	(void)x;
	(void)seq;
	(void)t3_ns;
}

bool exchange_sample(struct exchange *x, struct sample *out)
{
	/* TODO: hand out each finished exchange once. */
	(void)x;
	(void)out;
	return false;
}

int64_t exchange_offset(const struct sample *s)
{
	/* TODO (two-way time transfer): how far is this clock ahead of the master's? */
	(void)s;
	return 0;
}
