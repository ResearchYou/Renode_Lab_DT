/* Yours: the wall around the plugin. */
#include "ps.h"

/* Missing:
 *  - a memory domain that grants the plugin what it needs and nothing else
 *  - the plugin's own unprivileged thread
 *  - an answer for every job, and a good result handed to the control loop
 *  - a fault reported with thread, kind and address, and the plugin running again
 */

void ps_supervisor(void)
{
	for (;;) {
		k_sleep(K_FOREVER);
	}
}

int32_t ps_command(void)
{
	return 500;
}

void ps_on_fault(const struct ps_fault *f)
{
}
