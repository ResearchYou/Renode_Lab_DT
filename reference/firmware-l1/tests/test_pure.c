/* A few worked examples of the pure functions. Passing them is not the grade. */
#include <stdio.h>

#include "corridor.h"

static int cases, failed;

#define CHECK(x) do { cases++; if (!(x)) { failed++; printf("FAIL line %d: %s\n", __LINE__, #x); } } while (0)

int main(void)
{
	const struct plan p = { .cycle_ms = 8000, .main_ms = 3000, .cross_ms = 4000 };
	const uint8_t sync[] = { 0x0f, 0x01, 0x04, 0x00, 0x01, 0xe2, 0x40, 0xbe, 0xa5 };
	struct frame f;
	enum phase next = PH_G_MAIN;
	int consume;

	CHECK(clearance_ms(9000) == 750);
	CHECK(crc16_ccitt_false((const uint8_t *)"123456789", 9) == 0x29b1);
	CHECK(frame_parse(sync, sizeof sync, &f) == 0 && f.addr == 0x0f && f.type == 1 && f.len == 4);
	CHECK(offset_for_travel(1854, 6000) == 1852);
	CHECK(corridor_phase(12345, 1200, 6000) == 5145);
	CHECK(slew_ppm(2) == -400);
	CHECK(seq_step(PH_G_MAIN, 2999, 1, &p, 8000, &next, &consume) == 0);
	CHECK(seq_step(PH_G_MAIN, 3000, 1, &p, 8000, &next, &consume) == 1 && next == PH_Y_MAIN);
	CHECK(seq_step(PH_AR_MAIN, 100, 1, &p, 8000, &next, &consume) == 1 && next == PH_G_CROSS &&
	      consume == 1);
	CHECK(seq_aspects(PH_G_MAIN, PED_NONE, 0, 0, 0) == (LAMP_MAIN_G | LAMP_CROSS_R | LAMP_PED_R));

	printf("tests: %d cases, %d failed\n", cases, failed);
	return failed != 0;
}
