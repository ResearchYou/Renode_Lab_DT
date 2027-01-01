/* The charge controller.  Your code goes here: set up in hc_start(), one look per hc_tick().
 * This starter does nothing. */
#include <zephyr/kernel.h>

#include "hc.h"

void hc_start(void)
{
}

void hc_tick(void)
{
	k_msleep(10);
}
