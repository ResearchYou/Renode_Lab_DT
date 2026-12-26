/* A silent gateway: it only sleeps, never listens or answers. */
#include <zephyr/kernel.h>

#include "gateway.h"

void gateway_run(void)
{
	for (;;) {
		k_sleep(K_SECONDS(1));
	}
}
