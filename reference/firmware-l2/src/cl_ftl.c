/* CargoLog, translation layer of level 2: level 1 plus collection, spare sectors and retirement. */
#include <string.h>
#include <zephyr/kernel.h>

#include "cl.h"
#include "cl_flash.h"
#include "cl_pure.h"

#define SPS CL_PAGES_PER_SECTOR
#define MARK_AT 255
#define RESERVE 4 /* free sectors wanted before a write runs out of space */

static int loc[CL_LPNS]; /* page of a logical page, -1: none */
static uint32_t seqs[CL_LPNS], order[CL_SECTORS];
static int live[CL_SECTORS];
static bool blank[CL_SECTORS], marked[CL_SECTORS];
static int open_s = -1, next_i = SPS, last_s = -1;
static uint32_t seq = 1;
static uint8_t page_buf[CL_PAGE];
static uint8_t out_buf[CL_PAGE], raw_buf[CL_PAGE], check_buf[CL_PAGE];
static bool collecting;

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

static bool is_free(int s) { return !marked[s] && s != open_s && !live[s]; }

static int free_count(void)
{
	int n = 0;

	for (int s = 0; s < CL_SECTORS; s++) n += is_free(s);
	return n;
}

static bool take(void) /* round robin after the last opened sector, erasing if not blank */
{
	for (;;) {
		int s = -1;

		for (int i = CL_SECTORS - 1; i >= 0; i--)
			if (is_free(i) && i > last_s) s = i;
		for (int i = 0; s < 0 && i < CL_SECTORS; i++)
			if (is_free(i)) s = i;
		if (s < 0) return false;
		if (!blank[s]) {
			if (!cl_flash_erase((uint8_t)s)) {
				retire(s);
				continue;
			}
			order[s] = 0;
		}
		blank[s] = false;
		open_s = last_s = s;
		next_i = 0;
		return true;
	}
}

static bool make_room(void);

static int alloc_page(void)
{
	if (next_i >= SPS || open_s < 0) {
		open_s = -1;
		if (!collecting && !make_room()) return -1;
		if (next_i >= SPS || open_s < 0)
			if (!take()) return -1;
	}
	return open_s * SPS + next_i++;
}

/* A new copy of `lpn`: `data` with a new number, or the page `raw` as it is. */
static bool program(uint16_t lpn, const uint8_t *data, const uint8_t *raw)
{
	for (int tries = 0; tries < 40; tries++) {
		int page = alloc_page();
		uint32_t mine;

		if (page < 0) break;
		if (raw) {
			mine = seqs[lpn];
			memcpy(out_buf, raw, CL_PAGE);
		} else {
			mine = seq++;
			cl_pack(out_buf, lpn, mine, data);
		}
		if (!cl_flash_program((uint16_t)page, out_buf)) {
			retire(page / SPS);
			continue;
		}
		if (loc[lpn] >= 0) live[loc[lpn] / SPS]--;
		loc[lpn] = page;
		seqs[lpn] = mine;
		live[page / SPS]++;
		order[page / SPS] = MAX(order[page / SPS], mine);
		return true;
	}
	return false;
}

/* Copy a page: corrected and renumbered if it decodes, else as it is. */
static bool place(uint16_t lpn, const uint8_t raw[CL_PAGE])
{
	uint16_t got_lpn;
	uint32_t got_seq;

	memcpy(check_buf, raw, CL_PAGE);
	if (cl_check(check_buf, &got_lpn, &got_seq) != CL_GOOD)
		return program(lpn, NULL, raw);
	return program(lpn, check_buf + 6, NULL);
}

/* Move the live pages out of sector `v`. */
static bool collect(int v)
{
	uint16_t lpns[SPS];
	int pages[SPS], n = 0;
	bool ok = true;

	for (int i = 0; i < SPS; i++)
		for (int l = 0; l < CL_LPNS; l++)
			if (loc[l] == v * SPS + i) {
				pages[n] = loc[l];
				lpns[n++] = (uint16_t)l;
			}
	collecting = true;
	for (int k = 0; ok && k < n; k++) {
		cl_flash_read((uint16_t)pages[k], raw_buf);
		ok = place(lpns[k], raw_buf);
	}
	collecting = false;
	return ok;
}

/* Collect until RESERVE sectors are free; false: full. */
static bool make_room(void)
{
	for (int round = 0; round < 60; round++) {
		int v = -1;

		if (free_count() >= RESERVE) break;
		for (int s = 0; s < CL_SECTORS; s++) {
			if (marked[s] || s == open_s || !live[s]) continue;
			if (v < 0 || live[s] < live[v] || (live[s] == live[v] && order[s] < order[v]))
				v = s;
		}
		if (v < 0 || live[v] == SPS) break;
		if (!collect(v)) return false;
	}
	return true;
}

enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA])
{
	return program(lpn, data, NULL) ? CL_DONE : CL_FULL;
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
