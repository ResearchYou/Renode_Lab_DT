/* A few worked examples of the pure functions. Passing them is not the grade. */
#include <stdio.h>

#include "corridor.h"

static int cases, failed;

#define CHECK(x) do { cases++; if (!(x)) { failed++; printf("FAIL line %d: %s\n", __LINE__, #x); } } while (0)

int main(void)
{
	const struct plan p = { .cycle_ms = 8000, .main_ms = 3000, .cross_ms = 4000 };
	enum phase next = PH_G_MAIN;
	int consume;

	CHECK(clearance_ms(9000) == 750);
	CHECK(offset_for_travel(1854, 6000) == 1852);
	CHECK(corridor_phase(12345, 1200, 6000) == 5145);
	CHECK(slew_ppm(2) == -400);
	CHECK(seq_step(PH_G_MAIN, 2999, 1, &p, 8000, &next, &consume) == 0);
	CHECK(seq_step(PH_G_MAIN, 3000, 1, &p, 8000, &next, &consume) == 1 && next == PH_Y_MAIN);
	CHECK(seq_step(PH_AR_MAIN, 100, 1, &p, 8000, &next, &consume) == 1 && next == PH_G_CROSS &&
	      consume == 1);
	CHECK(seq_aspects(PH_G_MAIN, PED_NONE, 0, 0, 0) == (LAMP_MAIN_G | LAMP_CROSS_R | LAMP_PED_R));

	CHECK(crc16_ccitt_false((const uint8_t *)"123456789", 9) == 0x29B1);

	{
		/* cycle 8000, main 3000, offsets 0, 1850, 3700, 5550: cross is what is left */
		const struct frame f = {
			.addr = FRAME_ADDR_BROADCAST, .type = FRAME_TYPE_PLAN, .len = 12,
			.payload = { 0x1f, 0x40, 0x0b, 0xb8, 0x00, 0x00, 0x07, 0x3a, 0x0e, 0x74, 0x15, 0xae }
		};
		struct plan d = { 0 };

		CHECK(plan_decode(&f, &d) == 0 && d.cycle_ms == 8000 && d.main_ms == 3000 &&
		      d.cross_ms == 4200 && d.offset_ms[1] == 1850 && d.offset_ms[3] == 5550);
	}

	printf("tests: %d cases, %d failed\n", cases, failed);
	return failed != 0;
}
