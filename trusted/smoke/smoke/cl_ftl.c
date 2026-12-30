/* CargoLog smoke firmware: cargo.Policy() at level 1 (no collection, no erase).  One switch a
 * row: CL_RESUME, CL_NO_CORRECT, CL_MAP_NOT_REBUILT, CL_IGNORES_MARKS, CL_ALL_IN_RAM, and
 * CL_ANSWERS_EARLY in cl_flash.c.  CL_MEASURE: one erase of a blank sector and decode times. */
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "cl.h"
#include "cl_pure.h"

#define SPS CL_PAGES_PER_SECTOR
#define MARK_AT 255

static int loc[CL_LPNS]; /* page of a logical page, -1: none */
static uint32_t seqs[CL_LPNS];
static int live[CL_SECTORS];
static uint32_t order[CL_SECTORS];
static bool blank[CL_SECTORS], marked[CL_SECTORS];
static int open_s = -1, next_i = SPS, last_s = -1;
static uint32_t seq = 1;
static uint8_t page_buf[CL_PAGE];
#ifdef CL_ALL_IN_RAM
static uint8_t ram[CL_LPNS][CL_DATA];
static bool in_ram[CL_LPNS];
#endif

static bool all_ff(const uint8_t *p, int n)
{
	while (n--) {
		if (*p++ != 0xff) {
			return false;
		}
	}
	return true;
}

static void mount(void)
{
	int tail[CL_SECTORS];
	int newest = 0;
	uint32_t top = 0;

	for (int l = 0; l < CL_LPNS; l++) {
		loc[l] = -1;
	}
	for (int s = 0; s < CL_SECTORS; s++) {
		tail[s] = 0;
		blank[s] = true;
		for (int i = 0; i < SPS; i++) {
			uint16_t lpn;
			uint32_t got;

			cl_flash_read((uint16_t)(s * SPS + i), page_buf);
#ifdef CL_IGNORES_MARKS
			blank[s] = blank[s] && all_ff(page_buf, 250);
#else
			if (i == 0) {
				marked[s] = page_buf[MARK_AT] != 0xff;
			}
			blank[s] = blank[s] && all_ff(page_buf, CL_PAGE);
#endif
			if (!all_ff(page_buf, CL_PAGE)) {
				tail[s] = i + 1;
			}
			if (cl_check(page_buf, &lpn, &got) != CL_GOOD) {
				continue;
			}
			order[s] = MAX(order[s], got);
#ifndef CL_MAP_NOT_REBUILT
			if (cl_newer(got, loc[lpn] >= 0, seqs[lpn])) {
				loc[lpn] = s * SPS + i;
				seqs[lpn] = got;
			}
#endif
		}
	}
	for (int l = 0; l < CL_LPNS; l++) {
		if (loc[l] >= 0) {
			live[loc[l] / SPS]++;
			top = MAX(top, seqs[l]);
		}
	}
	for (int s = 0; s < CL_SECTORS; s++) {
		top = MAX(top, order[s]);
		if (order[s] > order[newest]) {
			newest = s;
		}
	}
	seq = top + 1;
	if (order[newest]) {
		last_s = newest;
	}
#ifdef CL_RESUME
	if (order[newest] && !marked[newest] && tail[newest] > 0 && tail[newest] < SPS) {
		open_s = newest;
		next_i = tail[newest];
	}
#else
	ARG_UNUSED(tail);
#endif
}

static bool is_free(int s)
{
	return !marked[s] && s != open_s && !live[s] && blank[s];
}

/* Open a blank sector, round robin after the last one. */
static bool take(void)
{
	int found = -1;

	for (int s = CL_SECTORS - 1; s >= 0; s--) {
		if (is_free(s) && s > last_s) {
			found = s;
		}
	}
	for (int s = 0; found < 0 && s < CL_SECTORS; s++) {
		if (is_free(s)) {
			found = s;
		}
	}
	if (found < 0) {
		return false;
	}
	blank[found] = false;
	open_s = last_s = found;
	next_i = 0;
	return true;
}

static int alloc_page(void)
{
	if (next_i >= SPS || open_s < 0) {
		open_s = -1;
		if (!take()) {
			return -1;
		}
	}
	return open_s * SPS + next_i++;
}

static void retire(int s)
{
	marked[s] = true;
	if (open_s == s) {
		open_s = -1;
		next_i = SPS;
	}
	memset(page_buf, 0xff, CL_PAGE);
	page_buf[MARK_AT] = 0;
	cl_flash_program((uint16_t)(s * SPS), page_buf);
}

enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA])
{
#ifdef CL_ALL_IN_RAM
	memcpy(ram[lpn], data, CL_DATA);
	in_ram[lpn] = true;
	return CL_DONE;
#else
	for (int tries = 0; tries < 40; tries++) {
		int page = alloc_page();
		uint32_t mine;

		if (page < 0) {
			break;
		}
		mine = seq++;
		cl_pack(page_buf, lpn, mine, data);
		if (!cl_flash_program((uint16_t)page, page_buf)) {
			retire(page / SPS);
			continue;
		}
		if (loc[lpn] >= 0) {
			live[loc[lpn] / SPS]--;
		}
		loc[lpn] = page;
		seqs[lpn] = mine;
		live[page / SPS]++;
		order[page / SPS] = MAX(order[page / SPS], mine);
		return CL_DONE;
	}
	return CL_FULL;
#endif
}

enum cl_status cl_read(uint16_t lpn, uint8_t data[CL_DATA])
{
#ifdef CL_ALL_IN_RAM
	if (!in_ram[lpn]) {
		return CL_EMPTY;
	}
	memcpy(data, ram[lpn], CL_DATA);
	return CL_DATA_OK;
#else
	uint16_t got_lpn;
	uint32_t got_seq;

	if (loc[lpn] < 0) {
		return CL_EMPTY;
	}
	cl_flash_read((uint16_t)loc[lpn], page_buf);
#ifndef CL_NO_CORRECT
	if (cl_check(page_buf, &got_lpn, &got_seq) != CL_GOOD) {
		return CL_DAMAGED;
	}
#else
	ARG_UNUSED(got_lpn);
	ARG_UNUSED(got_seq);
#endif
	memcpy(data, page_buf + 6, CL_DATA);
	return CL_DATA_OK;
#endif
}

#ifdef CL_MEASURE
static void measure(void)
{
	static uint8_t data[CL_DATA], packed[CL_PAGE];
	uint16_t lpn;
	uint32_t got, t0, one;

	for (int i = 0; i < CL_DATA; i++) {
		data[i] = (uint8_t)(i * 37 + 11);
	}
	cl_pack(packed, 1, 1, data);
	t0 = k_cycle_get_32();
	for (int i = 0; i < CL_SECTORS * SPS; i++) {
		memcpy(page_buf, packed, CL_PAGE);
		cl_check(page_buf, &lpn, &got);
	}
	one = k_cyc_to_us_floor32(k_cycle_get_32() - t0);
	t0 = k_cycle_get_32();
	for (int i = 0; i < CL_SECTORS * SPS; i++) {
		cl_flash_read((uint16_t)i, page_buf);
	}
	got = k_cyc_to_us_floor32(k_cycle_get_32() - t0);
	printk("MEASURE decode256_us=%u read256_us=%u\n", one, got);
	for (int s = CL_SECTORS - 1; s >= 0; s--) {
		if (is_free(s)) {
			cl_flash_erase((uint8_t)s);
			break;
		}
	}
}
#endif

/* a word no start-up code touches: after a cut it must hold the bench's fill, not KEPT */
static __noinit volatile uint32_t canary;
#define KEPT 0x600df00du

void cl_start(void)
{
	uint32_t id = cl_flash_id();
	uint32_t t0 = k_cycle_get_32();

	printk("NOINIT %08x\n", canary);
	canary = KEPT;
	mount();
	printk("MOUNT us=%u id=%06x\n", k_cyc_to_us_floor32(k_cycle_get_32() - t0), id);
#ifdef CL_MEASURE
	measure();
#endif
}
