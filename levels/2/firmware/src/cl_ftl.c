/* CargoLog, translation layer of level 1: map rebuilt at mount, writing out of place, no collection. */
#include <string.h>
#include <zephyr/kernel.h>

#include "cl.h"
#include "cl_flash.h"
#include "cl_pure.h"

#define SPS CL_PAGES_PER_SECTOR
#define MARK_AT 255

static int loc[CL_LPNS]; /* page of a logical page, -1: none */
static uint32_t seqs[CL_LPNS], order[CL_SECTORS];
static int live[CL_SECTORS];
static bool blank[CL_SECTORS], marked[CL_SECTORS];
static int open_s = -1, next_i = SPS, last_s = -1;
static uint32_t seq = 1;
static uint8_t page_buf[CL_PAGE];

static bool all_ff(const uint8_t *p, int n)
{
	while (n--)
		if (*p++ != 0xff) return false;
	return true;
}

static void retire(int s)
{
	marked[s] = true;
	if (open_s == s) { open_s = -1; next_i = SPS; }
	memset(page_buf, 0xff, CL_PAGE);
	page_buf[MARK_AT] = 0;
	cl_flash_program((uint16_t)(s * SPS), page_buf);
}

static void mount(void)
{
	int newest = 0;
	uint32_t top = 0;

	for (int l = 0; l < CL_LPNS; l++) loc[l] = -1;
	for (int s = 0; s < CL_SECTORS; s++) {
		blank[s] = true;
		for (int i = 0; i < SPS; i++) {
			uint16_t lpn;
			uint32_t got;

			cl_flash_read((uint16_t)(s * SPS + i), page_buf);
			if (i == 0) marked[s] = page_buf[MARK_AT] != 0xff;
			blank[s] = blank[s] && all_ff(page_buf, CL_PAGE);
			if (cl_check(page_buf, &lpn, &got) != CL_GOOD) continue;
			order[s] = MAX(order[s], got);
			if (cl_newer(got, loc[lpn] >= 0, seqs[lpn])) {
				loc[lpn] = s * SPS + i;
				seqs[lpn] = got;
			}
		}
	}
	for (int l = 0; l < CL_LPNS; l++)
		if (loc[l] >= 0) { live[loc[l] / SPS]++; top = MAX(top, seqs[l]); }
	for (int s = 0; s < CL_SECTORS; s++) {
		top = MAX(top, order[s]);
		if (order[s] > order[newest]) newest = s;
	}
	seq = top + 1;
	if (order[newest]) last_s = newest;
}

/* TODO(level 2): a sector with no live page left can be erased and used again. */
static bool is_free(int s) { return !marked[s] && s != open_s && !live[s] && blank[s]; }

/* TODO(level 2): erase a sector before it is used again; an erase can fail. */
static bool take(void) /* round robin after the last opened sector */
{
	int found = -1;

	for (int s = CL_SECTORS - 1; s >= 0; s--)
		if (is_free(s) && s > last_s)
			found = s;
	for (int s = 0; found < 0 && s < CL_SECTORS; s++)
		if (is_free(s))
			found = s;
	if (found < 0)
		return false;
	blank[found] = false;
	open_s = last_s = found;
	next_i = 0;
	return true;
}

static int alloc_page(void)
{
	if (next_i >= SPS || open_s < 0) {
		open_s = -1;
		if (!take()) return -1;
	}
	return open_s * SPS + next_i++;
}

/* TODO(level 2): make room before the last blank sector is used, not `full`. */
enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA])
{
	for (int tries = 0; tries < 40; tries++) {
		int page = alloc_page();
		uint32_t mine;

		if (page < 0) break;
		mine = seq++;
		cl_pack(page_buf, lpn, mine, data);
		if (!cl_flash_program((uint16_t)page, page_buf)) {
			retire(page / SPS);
			continue;
		}
		if (loc[lpn] >= 0) live[loc[lpn] / SPS]--;
		loc[lpn] = page;
		seqs[lpn] = mine;
		live[page / SPS]++;
		order[page / SPS] = MAX(order[page / SPS], mine);
		return CL_DONE;
	}
	return CL_FULL;
}

enum cl_status cl_read(uint16_t lpn, uint8_t data[CL_DATA])
{
	uint16_t got_lpn;
	uint32_t got_seq;

	if (loc[lpn] < 0) return CL_EMPTY;
	cl_flash_read((uint16_t)loc[lpn], page_buf);
	if (cl_check(page_buf, &got_lpn, &got_seq) != CL_GOOD) return CL_DAMAGED;
	memcpy(data, page_buf + 6, CL_DATA);
	return CL_DATA_OK;
}

void cl_start(void)
{
	mount();
}
