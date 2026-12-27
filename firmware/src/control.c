/* Your control loop. main() has set up the board (lamps all red) and calls uv_control() once;
 * it must never return.
 *
 * It owes, on this controller's own clock: the start-up sequence (rule R1), the cycle of the
 * plan in cfg (rules R3, R4 and R5), the pedestrian phase on request (rule R6) and, at every
 * instant, legal lamps (rules R2 and R7). The helpers it may use are in include/corridor.h.
 * Do not wait in a loop that polls the clock: sleep.
 */
#include <zephyr/sys/printk.h>

#include "corridor.h"

void uv_control(const struct uv_cfg *cfg)
{
	int64_t next_ms = uv_now_ms();

	printk("UV starter: controller %u is all red and waits for your control loop\n",
	       (unsigned)cfg->node);
	for (;;) {
		next_ms += 1000;
		uv_sleep_until_ms(next_ms);
	}
}
