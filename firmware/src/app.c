/* Your application. */
#include <zephyr/kernel.h>

#include "meter.h"

void app_run(void)
{
	for (;;) {
		k_sleep(K_FOREVER);
	}
}
