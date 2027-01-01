/* The interlocking.  Your code goes here: set up in rl_start(), one look per rl_scan(). */
#include <zephyr/kernel.h>

#include "rl.h"

void rl_start(void)
{
}

void rl_scan(void)
{
	k_msleep(10);
}
