/* The fatal error handler, the boot path and the acknowledgement. Yours to write. */
#include <zephyr/kernel.h>
#include <zephyr/fatal.h>
#include "watch.h"

/* Called by main before the workers start. */
void sw_app_start(void)
{
}

/* Called by the kernel when something has gone wrong. Do not return. */
void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
	for (;;) {
		k_cpu_idle();
	}
}
