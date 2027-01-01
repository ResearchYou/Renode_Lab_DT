/* HelioCharge harness: set up the board, call the participant's hc_start() once and then
 * hc_tick() for ever. */
#include "hc.h"

int main(void)
{
	hc_bench_init();
	hc_start();
	for (;;) {
		hc_tick();
	}
	return 0;
}
