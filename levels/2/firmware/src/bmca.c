/* Who is the best master? */
#include "sources.h"

int bmca_compare(const struct announce *a, const struct announce *b)
{
	/* TODO (ordered comparison): problem.md, section 5. */
	(void)a;
	(void)b;
	return 0;
}

void masters_announce(struct masters *m, const struct ptp_msg *msg, uint32_t now_ms)
{
	/* TODO (table with time-outs): remember who announced what, and when. */
	(void)m;
	(void)msg;
	(void)now_ms;
}

bool masters_best(struct masters *m, uint32_t now_ms, uint8_t id[PTP_ID_LEN])
{
	/* TODO: the best of those that have not gone silent. */
	(void)m;
	(void)now_ms;
	(void)id;
	return false;
}
