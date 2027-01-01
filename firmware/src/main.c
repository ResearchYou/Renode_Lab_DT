/* RailLock harness: set up the board, call the participant's rl_start() once and then
 * rl_scan() for ever.  Replaced before the build. */
#include "rl.h"

int main(void)
{
	rl_bench_init();
	rl_start();
	for (;;) {
		rl_scan();
	}
	return 0;
}
