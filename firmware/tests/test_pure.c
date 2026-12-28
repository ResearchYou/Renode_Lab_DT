/* The worked examples of the statement and a few more, on the host. Each line shows the raw
 * value your function returned. The grader runs these and more. */
#include <stdio.h>
#include <string.h>
#include <zephyr/sys/crc.h>
#include "watch.h"

static int cases, bad;

static void verdict(int ok)
{
	printf("  %s\n", ok ? "PASS" : "FAIL");
	cases++;
	bad += !ok;
}

static const struct sw_fault illegal = {SW_KIND_ILLEGAL, 0x08000404, 0x08000711, 0, 2, 0};
static const struct sw_fault panic = {SW_KIND_PANIC, 0x08003012, 0x08000815, 0, 3, 17};
/* the silent death of job 42 (level 2): kind 5, no pc, lr or code */
static const struct sw_fault silent = {5, 0, 0, 0, 42, 0};

static const uint32_t rec1[SW_REC_WORDS] = {
	0x53574154, 1, 1, 0x08000404, 0x08000711, 0, 2, 0, 0x8350B40E};
static const uint32_t rec7[SW_REC_WORDS] = {
	0x53574154, 7, 2, 0x08003012, 0x08000815, 0, 3, 17, 0xC20FDA1A};

static const uint32_t rec8[SW_REC_WORDS] = {
	0x53574154, 8, 5, 0, 0, 0, 42, 0, 0x04079C1A};

static void check(const uint32_t *w, size_t n, uint32_t want)
{
	uint32_t got = sw_check(w, n);

	printf("sw_check %u word(s) from %08x got=%08x", (unsigned)n, (unsigned)w[0], (unsigned)got);
	verdict(got == want);
}

static void build(uint32_t seq, const struct sw_fault *f, const uint32_t *want)
{
	uint32_t got[SW_REC_WORDS] = {0};

	sw_record_build(got, seq, f);
	printf("sw_record_build %u got=", (unsigned)seq);
	for (int i = 0; i < SW_REC_WORDS; i++) {
		printf("%08x ", (unsigned)got[i]);
	}
	verdict(!memcmp(got, want, sizeof(got)));
}

static void build_check(void)
{
	uint32_t got[SW_REC_WORDS] = {0};
	uint32_t want;

	sw_record_build(got, 2, &illegal);
	want = crc32_ieee((const uint8_t *)got, 8 * sizeof(uint32_t));
	printf("sw_record_build 2 check word got=%08x of=%08x", (unsigned)got[8], (unsigned)want);
	verdict(got[1] == 2 && got[8] == want);
}

static void valid(const char *name, const uint32_t *rec, bool want)
{
	bool got = sw_record_valid(rec);

	printf("sw_record_valid %s got=%d", name, got);
	verdict(got == want);
}

/* A ring as a correct firmware leaves it: slot i holds number seq[i] (0: never written). */
static void ring_of(uint32_t ring[SW_SLOTS][SW_REC_WORDS], const uint32_t seq[SW_SLOTS], int torn)
{
	memset(ring, 0, SW_SLOTS * SW_REC_WORDS * sizeof(uint32_t));
	for (int s = 0; s < SW_SLOTS; s++) {
		if (seq[s] == 0) {
			continue;
		}
		memcpy(ring[s], rec1, sizeof(rec1));
		ring[s][1] = seq[s];
		ring[s][8] = crc32_ieee((const uint8_t *)ring[s], 8 * sizeof(uint32_t));
	}
	if (torn >= 0) {
		ring[torn][8] ^= 1;
	}
}

static void slots(const char *name, uint32_t a, uint32_t b, uint32_t c, uint32_t d, int torn,
		  int newest, int next)
{
	uint32_t ring[SW_SLOTS][SW_REC_WORDS];
	const uint32_t seq[SW_SLOTS] = {a, b, c, d};
	int got;

	ring_of(ring, seq, torn);
	got = sw_newest((const uint32_t (*)[SW_REC_WORDS])ring);
	printf("sw_newest %s got=%d", name, got);
	verdict(got == newest);
	got = sw_next_slot((const uint32_t (*)[SW_REC_WORDS])ring);
	printf("sw_next_slot %s got=%d", name, got);
	verdict(got == next);
}

static void frame(const char *name, const uint32_t *rec, const char *want)
{
	uint8_t f[SW_FRAME_LEN];
	char got[2 * SW_FRAME_LEN + 1] = "";

	memset(f, 0xEE, sizeof(f));
	sw_boot_frame(f, rec);
	for (int i = 0; i < SW_FRAME_LEN; i++) {
		snprintf(&got[2 * i], 3, "%02x", f[i]);
	}
	printf("sw_boot_frame %s got=%s", name, got);
	verdict(!strcmp(got, want));
}

int main(void)
{
	const uint32_t zero[SW_REC_WORDS] = {0};
	const uint32_t magic[] = {SW_MAGIC};
	const uint32_t one_two[] = {1, 2};
	uint32_t changed[SW_REC_WORDS];

	check(zero, 1, 0x2144DF1C);
	check(magic, 1, 0x13EB6BC3);
	check(one_two, 2, 0x0381177C);

	build(1, &illegal, rec1);
	build(7, &panic, rec7);
	build(8, &silent, rec8);
	build_check();

	memcpy(changed, rec1, sizeof(changed));
	changed[4] ^= 2;
	valid("record 1", rec1, true);
	valid("record 1 with word 4 changed", changed, false);
	valid("nine zero words", zero, false);

	slots("empty ring", 0, 0, 0, 0, -1, -1, 0);
	slots("numbers 1 2 - -", 1, 2, 0, 0, -1, 1, 2);
	slots("numbers 5 6 3 4", 5, 6, 3, 4, -1, 1, 2);
	slots("5 6 3 4, slot 2 torn", 5, 6, 3, 4, 2, 1, 2);

	frame("no record", NULL,
	      "5a00000000000000000000000000000000000000000000000000000000000000000000000000dd");
	frame("record 1", rec1,
	      "5a0154415753010000000100000004040008110700080000000002000000000000000eb45083ef");
	frame("record 7", rec7,
	      "5a0154415753070000000200000012300008150800080000000003000000110000001ada0fc214");
	frame("record 8, a silent death", rec8,
	      "5a015441575308000000050000000000000000000000000000002a000000000000001a9c070472");

	printf("%d of %d cases right\n", cases - bad, cases);
	return bad != 0;
}
