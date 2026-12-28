/* Reference: the record, the ring and the boot report. */
#include <string.h>
#include <zephyr/sys/crc.h>
#include "watch.h"

uint32_t sw_check(const uint32_t *w, size_t n)
{
	return crc32_ieee((const uint8_t *)w, n * sizeof(uint32_t));
}

void sw_record_build(uint32_t rec[SW_REC_WORDS], uint32_t seq, const struct sw_fault *f)
{
	rec[0] = SW_MAGIC;
	rec[1] = seq;
	rec[2] = f->kind;
	rec[3] = f->pc;
	rec[4] = f->lr;
	rec[5] = f->context;
	rec[6] = f->job;
	rec[7] = f->code;
	rec[8] = sw_check(rec, 8);
}

bool sw_record_valid(const uint32_t rec[SW_REC_WORDS])
{
	return rec[0] == SW_MAGIC && rec[8] == sw_check(rec, 8);
}

int sw_newest(const uint32_t ring[SW_SLOTS][SW_REC_WORDS])
{
	int best = -1;

	for (int i = 0; i < SW_SLOTS; i++) {
		if (sw_record_valid(ring[i]) && (best < 0 || ring[i][1] > ring[best][1])) {
			best = i;
		}
	}
	return best;
}

/* An empty or torn slot first, else the oldest. */
int sw_next_slot(const uint32_t ring[SW_SLOTS][SW_REC_WORDS])
{
	int oldest = 0;

	for (int i = 0; i < SW_SLOTS; i++) {
		if (!sw_record_valid(ring[i])) {
			return i;
		}
		if (ring[i][1] < ring[oldest][1]) {
			oldest = i;
		}
	}
	return oldest;
}

/* poly 0x07, init 0 (Zephyr has a crc8() of its own with another signature) */
static uint8_t frame_crc(const uint8_t *p, size_t n)
{
	uint8_t c = 0;

	while (n--) {
		c ^= *p++;
		for (int i = 0; i < 8; i++) {
			c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x07) : (uint8_t)(c << 1);
		}
	}
	return c;
}

void sw_boot_frame(uint8_t f[SW_FRAME_LEN], const uint32_t *rec)
{
	memset(f, 0, SW_FRAME_LEN);
	f[0] = SW_FRAME_SOF;
	f[1] = rec != NULL;
	if (rec != NULL) {
		/* the core is little-endian, as the report is */
		memcpy(&f[2], rec, SW_REC_WORDS * sizeof(uint32_t));
	}
	f[SW_FRAME_LEN - 1] = frame_crc(f, SW_FRAME_LEN - 1);
}
