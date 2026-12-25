/* Who is the best master? An ordered comparison, and a table of those heard lately. */
#include <string.h>

#include "sources.h"

#define SILENT_MS 1600 /* three Announce intervals; one lost message is a gap of two */

int bmca_compare(const struct announce *a, const struct announce *b)
{
	if (a->priority1 != b->priority1) {
		return a->priority1 < b->priority1 ? -1 : 1;
	}
	if (a->clock_class != b->clock_class) {
		return a->clock_class < b->clock_class ? -1 : 1;
	}
	if (a->accuracy != b->accuracy) {
		return a->accuracy < b->accuracy ? -1 : 1;
	}
	if (a->variance != b->variance) {
		return a->variance < b->variance ? -1 : 1;
	}
	if (a->priority2 != b->priority2) {
		return a->priority2 < b->priority2 ? -1 : 1;
	}
	return memcmp(a->identity, b->identity, sizeof(a->identity));
}

void masters_announce(struct masters *m, const struct ptp_msg *msg, uint32_t now_ms)
{
	struct master_entry *place = &m->entry[0];

	for (int i = 0; i < MASTERS; i++) {
		struct master_entry *e = &m->entry[i];

		if (e->used && memcmp(e->source, msg->source, PTP_ID_LEN) == 0) {
			place = e;
			break;
		}
		/* No entry yet: take a free one, or the one that has been silent longest. */
		if (place->used && (!e->used || now_ms - e->heard_ms > now_ms - place->heard_ms)) {
			place = e;
		}
	}
	place->heard = place->used && memcmp(place->source, msg->source, PTP_ID_LEN) == 0 ? place->heard + 1 : 1;
	place->used = true;
	place->heard_ms = now_ms;
	memcpy(place->source, msg->source, PTP_ID_LEN);
	place->announce = msg->announce;
}

bool masters_best(struct masters *m, uint32_t now_ms, uint8_t id[PTP_ID_LEN])
{
	const struct master_entry *best = NULL;

	for (int i = 0; i < MASTERS; i++) {
		struct master_entry *e = &m->entry[i];

		if (e->used && now_ms - e->heard_ms > SILENT_MS) {
			e->used = false;
		}
		if (e->used && e->heard >= 2 && (best == NULL || bmca_compare(&e->announce, &best->announce) < 0)) {
			best = e;
		}
	}
	if (best == NULL) {
		return false;
	}
	memcpy(id, best->source, PTP_ID_LEN);
	return true;
}
