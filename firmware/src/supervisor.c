/* Yours: the wall around the plugin. */
#include "ps.h"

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
