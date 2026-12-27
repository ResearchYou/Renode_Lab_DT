/* The harness alone: a sched.c that does nothing at all. */
#include <zephyr/kernel.h>

#include "sched.h"

void sched_on_command(int mode)
{
	ARG_UNUSED(mode);
}

void sched_run(void)
{
	k_sleep(K_FOREVER);
}
