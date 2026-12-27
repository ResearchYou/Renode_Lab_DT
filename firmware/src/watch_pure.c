/* The record, the ring and the boot report. Yours to write; tests/run.sh checks them. */
#include <string.h>
#include <zephyr/sys/crc.h>
#include "watch.h"

/* CRC-32 (IEEE, crc32_ieee) over n words. */
uint32_t sw_check(const uint32_t *w, size_t n)
{
	return 0;
}

/* The nine words of a record: magic, sequence, kind, pc, lr, context, job, code, check. */
void sw_record_build(uint32_t rec[SW_REC_WORDS], uint32_t seq, const struct sw_fault *f)
{
	memset(rec, 0, SW_REC_WORDS * sizeof(rec[0]));
}

bool sw_record_valid(const uint32_t rec[SW_REC_WORDS])
{
	return false;
}

/* The slot of the valid record with the highest sequence number, -1 if there is none. */
int sw_newest(const uint32_t ring[SW_SLOTS][SW_REC_WORDS])
{
	return -2;
}

/* The slot the next record goes to. */
int sw_next_slot(const uint32_t ring[SW_SLOTS][SW_REC_WORDS])
{
	return -2;
}

/* The 39 bytes of the boot report; rec is NULL when there is no record. */
void sw_boot_frame(uint8_t f[SW_FRAME_LEN], const uint32_t *rec)
{
	memset(f, 0, SW_FRAME_LEN);
}
