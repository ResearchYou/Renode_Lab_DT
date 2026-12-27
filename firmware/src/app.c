/* Your application.
 *
 * It must answer every request within 2000 us of its last byte, count every pulse, read the
 * temperature once at every grid instant from meter_start() on and at no other time, and leave
 * the processor asleep when there is nothing to do. Never returns. */
#include <zephyr/kernel.h>

#include "meter.h"

void app_run(void)
{
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
