/* Host suite of the TM24 pure functions (plain C, no Zephyr).
 * Vectors: DATASHEET.md worked examples and tm24.py draw() samples of seeds 1, 2, 3,
 * 977 and 4242 at t = 0, 15 and 30 s. */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "tm24.h"

static int failures;

#define CHECK(cond, ...) do { if (!(cond)) { \
	printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); \
	failures++; } } while (0)

static const uint8_t PROM_WORKED[22] = {
	0x20, 0xd0, 0xff, 0x7e, 0x00, 0xc8, 0xfe, 0x5c, 0x00, 0x78, 0xff,
	0xd8, 0xff, 0xe4, 0x00, 0x16, 0xfd, 0x76, 0x03, 0x20, 0xff, 0xff,
};

static const int16_t WORKED_CAL[10] = { 8400, -130, 200, -420, 120, -40, -28, 22, -650, 800 };

struct vec {
	const int16_t *cal;
	int32_t p_raw, t_raw, p_pa, t_centi;
};

static const int16_t CAL1[10] = { -7598, -115, 165, 829, -40, -59, -35, 40, -492, 1496 };
static const int16_t CAL2[10] = { -10147, -71, 196, -803, 328, -143, -23, -34, -1490, -1203 };
static const int16_t CAL3[10] = { -4203, -144, 227, 690, 94, -267, -34, -30, 1428, -581 };
static const int16_t CAL977[10] = { 8655, -214, 218, 386, 181, -4, -44, -38, -1587, -335 };
static const int16_t CAL4242[10] = { 1621, -57, 228, 438, -172, -160, -20, 15, 622, -1224 };

static const struct vec VECTORS[] = {
	{ WORKED_CAL, 1870235, -631834, 101325, 2150 },
	{ CAL1, 2547123, -508646, 94834, 2150 },
	{ CAL1, 2618096, -444046, 97687, 1865 },
	{ CAL1, 2563855, -379212, 95537, 1580 },
	{ CAL2, 2227816, -622263, 98070, 1556 },
	{ CAL2, 2287229, -639360, 100981, 1601 },
	{ CAL2, 2278786, -656456, 100611, 1646 },
	{ CAL3, 1814074, -628762, 97157, 2298 },
	{ CAL3, 1802327, -554070, 96403, 1998 },
	{ CAL3, 1855936, -479860, 99253, 1698 },
	{ CAL977, 1740785, -464901, 102476, 2463 },
	{ CAL977, 1773046, -419286, 104082, 2223 },
	{ CAL977, 1730019, -373672, 101690, 1983 },
	{ CAL4242, 1791908, -1208491, 101826, 2868 },
	{ CAL4242, 1733828, -1324818, 98685, 3168 },
	{ CAL4242, 1799094, -1440325, 102346, 3468 },
};

static void test_crc(void)
{
	CHECK(tm24_prom_crc(PROM_WORKED) == 0x4992, "worked PROM CRC 0x%04x",
	      tm24_prom_crc(PROM_WORKED));
	/* The PROM of seeds 1, 2, 3, 977 and 4242 (calibration words, 0xffff, CRC). */
	static const uint8_t CAL_PROM[5][22] = {
		{ 0xe2, 0x52, 0xff, 0x8d, 0x00, 0xa5, 0x03, 0x3d, 0xff, 0xd8, 0xff,
		  0xc5, 0xff, 0xdd, 0x00, 0x28, 0xfe, 0x14, 0x05, 0xd8, 0xff, 0xff },
		{ 0xd8, 0x5d, 0xff, 0xb9, 0x00, 0xc4, 0xfc, 0xdd, 0x01, 0x48, 0xff,
		  0x71, 0xff, 0xe9, 0xff, 0xde, 0xfa, 0x2e, 0xfb, 0x4d, 0xff, 0xff },
		{ 0xef, 0x95, 0xff, 0x70, 0x00, 0xe3, 0x02, 0xb2, 0x00, 0x5e, 0xfe,
		  0xf5, 0xff, 0xde, 0xff, 0xe2, 0x05, 0x94, 0xfd, 0xbb, 0xff, 0xff },
		{ 0x21, 0xcf, 0xff, 0x2a, 0x00, 0xda, 0x01, 0x82, 0x00, 0xb5, 0xff,
		  0xfc, 0xff, 0xd4, 0xff, 0xda, 0xf9, 0xcd, 0xfe, 0xb1, 0xff, 0xff },
		{ 0x06, 0x55, 0xff, 0xc7, 0x00, 0xe4, 0x01, 0xb6, 0xff, 0x54, 0xff,
		  0x60, 0xff, 0xec, 0x00, 0x0f, 0x02, 0x6e, 0xfb, 0x38, 0xff, 0xff },
	};
	static const uint16_t CAL_CRC[5] = { 0xa9d0, 0xd9fb, 0x4b7e, 0x8528, 0x6290 };

	for (int i = 0; i < 5; i++) {
		CHECK(tm24_prom_crc(CAL_PROM[i]) == CAL_CRC[i], "seed vector %d CRC 0x%04x",
		      i, tm24_prom_crc(CAL_PROM[i]));
	}
}

static void test_compensate(void)
{
	for (unsigned i = 0; i < sizeof(VECTORS) / sizeof(VECTORS[0]); i++) {
		struct tm24_reading r = tm24_compensate(VECTORS[i].p_raw, VECTORS[i].t_raw,
							VECTORS[i].cal);
		CHECK(r.p_pa == VECTORS[i].p_pa, "vector %u P %d != %d", i, r.p_pa,
		      VECTORS[i].p_pa);
		CHECK(r.t_centi == VECTORS[i].t_centi, "vector %u T %d != %d", i, r.t_centi,
		      VECTORS[i].t_centi);
	}
	/* In this sample several products of the formula do not fit in 32 bits;
	 * the expected values are those of exact integers. */
	struct tm24_reading big = tm24_compensate(2618096, -444046, CAL1);
	CHECK(big.p_pa == 97687 && big.t_centi == 1865, "seed 1 mid sample");
}

static void test_fifo_times(void)
{
	int32_t out[16];

	memset(out, 0x5a, sizeof(out));
	tm24_fifo_times(1234, 4, out);
	int32_t want4[4] = { 1204, 1214, 1224, 1234 };

	for (int k = 0; k < 4; k++) {
		CHECK(out[k] == want4[k], "fifo_times(1234,4)[%d] = %d", k, out[k]);
	}
	tm24_fifo_times(500, 1, out);
	CHECK(out[0] == 500, "fifo_times(500,1) = %d", out[0]);
	int32_t want16[16];

	for (int k = 0; k < 16; k++) {
		want16[k] = 1000 - 10 * (15 - k);
	}
	tm24_fifo_times(1000, 16, out);

	for (int k = 0; k < 16; k++) {
		CHECK(out[k] == want16[k], "fifo_times(1000,16)[%d] = %d", k, out[k]);
	}
	tm24_fifo_times(100, 0, out);
}

int main(void)
{
	test_crc();
	test_compensate();
	test_fifo_times();
	if (failures) {
		printf("%d failure(s)\n", failures);
		return 1;
	}
	printf("tm24 host suite: all checks passed\n");
	return 0;
}
