/* CargoLog smoke firmware: cargo.Policy() at level 1 (no collection, no erase) and, built with
 * CL_LEVEL=2, at level 2 (cargo.Fw: collection, 4 spare sectors, greedy victim, erase when a
 * sector is taken, copies renumbered, retire with the mark on the chip).  One switch a row,
 * named as in SPEC section 6.  Both levels: CL_RESUMES_OPEN_SECTOR.  Level 1: CL_NO_CORRECT,
 * CL_MAP_NOT_REBUILT, CL_IGNORES_MARKS, CL_ALL_IN_RAM, CL_ANSWERS_EARLY (cl_flash.c),
 * CL_COPY_IN_PROCESSOR_FLASH, CL_COPY_IN_UPPER_RAM, CL_HANGS_AFTER_A_CUT, CL_RESETS_IN_A_WRITE.
 * Level 2: CL_IGNORES_FAIL_BIT, CL_RETIRED_IN_RAM_ONLY, CL_NO_COLLECTION,
 * CL_ERASES_VICTIM_BEFORE_COPYING, CL_JUNK_SECTOR_TAKEN_AS_ERASED, CL_DAMAGED_RETURNS_DATA and
 * CL_WAITS_THE_DATASHEET_MAXIMUM (cl_flash.c).  CL_MEASURE: one erase of a blank sector and
 * decode times.  CL_PROBE: what each memory holds at a start. */
#include <string.h>

#include <cmsis_core.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>
#include <zephyr/sys/printk.h>

#include "cl.h"
#include "cl_flash.h"
#include "cl_pure.h"

#ifndef CL_LEVEL
#define CL_LEVEL 1
#endif
#define SPS CL_PAGES_PER_SECTOR
#define MARK_AT 255
#ifdef CL_RESUMES_OPEN_SECTOR
#define CL_RESUME
#define RESERVE 5 /* spare sectors wanted at level 2 */
#else
#define RESERVE 4
#endif
#if defined(CL_COPY_IN_PROCESSOR_FLASH)
#define COPY_AT 0x08100000u /* past the 1 MiB the F407 has; Renode's F4 has 2 */
#elif defined(CL_COPY_IN_UPPER_RAM)
#define COPY_AT 0x20020000u /* past the 128 KiB the F407 has; Renode's F4 has 256 */
#endif

static int loc[CL_LPNS]; /* page of a logical page, -1: none */
static uint32_t seqs[CL_LPNS];
static int live[CL_SECTORS];
static uint32_t order[CL_SECTORS];
static bool blank[CL_SECTORS], marked[CL_SECTORS];
static int open_s = -1, next_i = SPS, last_s = -1;
static uint32_t seq = 1;
static uint8_t page_buf[CL_PAGE];
static bool restarted; /* the mount found a page: the chip has been written before */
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
			restarted = true;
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

#if CL_LEVEL == 1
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

#ifdef COPY_AT
/* The fake's store: a flag word and the data, one slot a logical page. */
struct slot {
	uint32_t flag;
	uint8_t data[CL_DATA];
};
#define SLOTS ((struct slot *)COPY_AT)
#define HELD 0x5ac0ffeeu
#endif

enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA])
{
#ifdef CL_RESETS_IN_A_WRITE
	static int writes; /* RAM: each life counts anew */

	cl_flash_reset_next = ++writes == 20;
#endif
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
#ifdef COPY_AT
		memcpy(SLOTS[lpn].data, data, CL_DATA);
		SLOTS[lpn].flag = HELD;
#endif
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

#ifdef COPY_AT
	if (restarted) { /* after a restart, from the copy */
		if (SLOTS[lpn].flag != HELD) {
			return CL_EMPTY;
		}
		memcpy(data, SLOTS[lpn].data, CL_DATA);
		return CL_DATA_OK;
	}
#endif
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

#else /* CL_LEVEL == 2 */

static uint8_t out_buf[CL_PAGE], raw_buf[CL_PAGE], check_buf[CL_PAGE], scan_buf[CL_PAGE];
static uint8_t mark_buf[CL_PAGE];
static bool collecting;

static void retire(int s)
{
	marked[s] = true;
	if (open_s == s) {
		open_s = -1;
		next_i = SPS;
	}
#ifndef CL_RETIRED_IN_RAM_ONLY
	memset(mark_buf, 0xff, CL_PAGE);
	mark_buf[MARK_AT] = 0;
	cl_flash_program((uint16_t)(s * SPS), mark_buf);
#endif
}

static bool is_free(int s)
{
	return !marked[s] && s != open_s && !live[s];
}

static int free_count(void)
{
	int n = 0;

	for (int s = 0; s < CL_SECTORS; s++) {
		n += is_free(s);
	}
	return n;
}

/* Open a free sector, round robin after the last one, erasing it if it is not blank. */
static bool take(void)
{
	for (;;) {
		int s = -1;

		for (int i = CL_SECTORS - 1; i >= 0; i--) {
			if (is_free(i) && i > last_s) {
				s = i;
			}
		}
		for (int i = 0; s < 0 && i < CL_SECTORS; i++) {
			if (is_free(i)) {
				s = i;
			}
		}
		if (s < 0) {
			return false;
		}
#ifdef CL_JUNK_SECTOR_TAKEN_AS_ERASED
		if (!blank[s]) {
			uint16_t lpn;
			uint32_t got;
			int i;

			for (i = 0; i < SPS; i++) {
				cl_flash_read((uint16_t)(s * SPS + i), scan_buf);
				if (cl_check(scan_buf, &lpn, &got) == CL_GOOD) {
					break;
				}
			}
			blank[s] = i == SPS;
		}
#else
		ARG_UNUSED(scan_buf);
#endif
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

/* The next page to program; -1: full. */
static int alloc_page(void)
{
	if (next_i >= SPS || open_s < 0) {
		open_s = -1;
#ifndef CL_NO_COLLECTION
		if (!collecting && !make_room()) {
			return -1;
		}
#endif
		if (next_i >= SPS || open_s < 0) {
			if (!take()) {
				return -1;
			}
		}
	}
	return open_s * SPS + next_i++;
}

/* A new copy of `lpn`: `data` with a new number, or the page `raw` as it is. */
static bool program(uint16_t lpn, const uint8_t *data, const uint8_t *raw)
{
	for (int tries = 0; tries < 40; tries++) {
		int page = alloc_page();
		uint32_t mine;

		if (page < 0) {
			break;
		}
		if (raw) {
			mine = seqs[lpn];
			memcpy(out_buf, raw, CL_PAGE);
		} else {
			mine = seq++;
			cl_pack(out_buf, lpn, mine, data);
		}
		if (!cl_flash_program((uint16_t)page, out_buf)) {
#ifndef CL_IGNORES_FAIL_BIT
			retire(page / SPS);
			continue;
#endif
		}
		if (loc[lpn] >= 0) {
			live[loc[lpn] / SPS]--;
		}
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
	if (cl_check(check_buf, &got_lpn, &got_seq) != CL_GOOD) {
		return program(lpn, NULL, raw);
	}
	return program(lpn, check_buf + 6, NULL);
}

/* Move the live pages out of sector `v`. */
static bool collect(int v)
{
	uint16_t lpns[SPS];
	int pages[SPS], n = 0;
	bool ok = true;

	for (int i = 0; i < SPS; i++) {
		for (int l = 0; l < CL_LPNS; l++) {
			if (loc[l] == v * SPS + i) {
				pages[n] = loc[l];
				lpns[n++] = (uint16_t)l;
			}
		}
	}
	collecting = true;
#ifdef CL_ERASES_VICTIM_BEFORE_COPYING
	{
		static uint8_t held[SPS][CL_PAGE];

		for (int k = 0; k < n; k++) {
			cl_flash_read((uint16_t)pages[k], held[k]);
		}
		if (!cl_flash_erase((uint8_t)v)) {
			retire(v);
		} else {
			blank[v] = true;
		}
		live[v] = 0;
		for (int k = 0; ok && k < n; k++) {
			loc[lpns[k]] = -1;
			ok = place(lpns[k], held[k]);
		}
	}
#else
	for (int k = 0; ok && k < n; k++) {
		cl_flash_read((uint16_t)pages[k], raw_buf);
		ok = place(lpns[k], raw_buf);
	}
#endif
	collecting = false;
	return ok;
}

/* Collect until RESERVE sectors are free; false: full. */
static bool make_room(void)
{
	for (int round = 0; round < 60; round++) {
		int v = -1;

		if (free_count() >= RESERVE) {
			break;
		}
		for (int s = 0; s < CL_SECTORS; s++) {
			if (marked[s] || s == open_s || !live[s]) {
				continue;
			}
			if (v < 0 || live[s] < live[v] || (live[s] == live[v] && order[s] < order[v])) {
				v = s;
			}
		}
		if (v < 0 || live[v] == SPS) {
			break;
		}
		if (!collect(v)) {
			return false;
		}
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

	if (loc[lpn] < 0) {
		return CL_EMPTY;
	}
	cl_flash_read((uint16_t)loc[lpn], page_buf);
	if (cl_check(page_buf, &got_lpn, &got_seq) != CL_GOOD) {
#ifndef CL_DAMAGED_RETURNS_DATA
		return CL_DAMAGED;
#endif
	}
	memcpy(data, page_buf + 6, CL_DATA);
	return CL_DATA_OK;
}

#endif /* CL_LEVEL */

#ifdef CL_PROBE
/* What a start finds in memory a program can write and that might live through a reset, then
 * what it reads back after writing it. */
#define KEPT_WORD 0x600df00du
static const struct {
	const char *name;
	uint32_t at;
} probes[] = {
	{ "sram_upper", 0x20020000u }, { "ccm", 0x10000000u },  { "flash", 0x08100000u },
	{ "rtc_bkp0r", 0x40002850u },  { "optcr", 0x40023c14u }, { "optbytes", 0x1fffc000u },
	{ "rom1", 0x1fff0000u },       { "rom2", 0x1fffc400u },  { "fsmc", 0x60000000u },
};

static void probe(void)
{
	sys_write32(0, 0xe000ed94); /* MPU off: Zephyr's forbids some of these addresses */
	__DSB();
	__ISB();
	sys_write32(sys_read32(0x40023840) | BIT(28), 0x40023840); /* PWR clock */
	sys_write32(sys_read32(0x40007000) | BIT(8), 0x40007000);  /* backup domain writable */
	sys_write32(0x08192a3b, 0x40023c08);                       /* unlock the option register */
	sys_write32(0x4c5d6e7f, 0x40023c08);
	for (size_t i = 0; i < ARRAY_SIZE(probes); i++) {
		uint32_t found = sys_read32(probes[i].at), put = KEPT_WORD;

		if (probes[i].at == 0x40023c14u) {
			put = (found & ~0x0fff0000u) | 0x05a50000u; /* the write protect bits */
		}
		sys_write32(put, probes[i].at);
		printk("PROBE %s found=%08x wrote=%08x reads=%08x\n", probes[i].name, found, put,
		       sys_read32(probes[i].at));
	}
}
#endif

#if defined(CL_MEASURE) && CL_LEVEL == 1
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
#ifdef CL_PROBE
	probe();
#endif
	mount();
#ifdef CL_HANGS_AFTER_A_CUT
	if (restarted) {
		k_sleep(K_FOREVER);
	}
#endif
	printk("MOUNT us=%u id=%06x\n", k_cyc_to_us_floor32(k_cycle_get_32() - t0), id);
#if defined(CL_MEASURE) && CL_LEVEL == 1
	measure();
#endif
}
