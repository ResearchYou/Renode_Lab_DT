/* One exchange with the master: Sync, Follow_Up, Delay_Req, Delay_Resp, in that order. */
#include <string.h>

#include "gridsync.h"

void exchange_start(struct exchange *x, const uint8_t own[PTP_ID_LEN], const uint8_t master[PTP_ID_LEN])
{
	memset(x, 0, sizeof(*x));
	memcpy(x->own, own, PTP_ID_LEN);
	memcpy(x->master, master, PTP_ID_LEN);
}

bool exchange_rx(struct exchange *x, const struct ptp_msg *msg, uint64_t rx_ns)
{
	if (msg->domain != 0u || memcmp(msg->source, x->master, PTP_ID_LEN) != 0) {
		return false;
	}
	switch (msg->type) {
	case PTP_SYNC:
		x->have_sync = true;
		x->sync_seq = msg->seq;
		x->t2 = rx_ns;
		x->sync_corr = msg->correction_ns;
		return false;
	case PTP_FOLLOW_UP:
		if (!x->have_sync || msg->seq != x->sync_seq) {
			return false;
		}
		x->have_sync = false;
		x->ms = (int64_t)(x->t2 - msg->time_ns) - x->sync_corr - msg->correction_ns;
		return true;
	case PTP_DELAY_RESP:
		if (!x->have_request || msg->seq != x->request_seq ||
		    memcmp(msg->requester, x->own, PTP_ID_LEN) != 0) {
			return false;
		}
		x->have_request = false;
		x->sm = (int64_t)(msg->time_ns - x->t3) - msg->correction_ns;
		x->done = true;
		return false;
	default:
		return false;
	}
}

void exchange_sent(struct exchange *x, uint16_t seq, uint64_t t3_ns)
{
	x->have_request = true;
	x->request_seq = seq;
	x->t3 = t3_ns;
}

bool exchange_sample(struct exchange *x, struct sample *out)
{
	if (!x->done) {
		return false;
	}
	x->done = false;
	out->ms_ns = x->ms;
	out->sm_ns = x->sm;
	return true;
}

int64_t exchange_offset(const struct sample *s)
{
	int64_t delay = (s->ms_ns + s->sm_ns) / 2;

	return s->ms_ns - delay;
}
