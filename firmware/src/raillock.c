/* The interlocking.  Your code goes here: set up in rl_start(), one look per rl_scan().
 * Missing: the answer to the desk's request, the locking of a route's sections, the point
 * drives and their detection with its time limit, the signals, the release of a route after
 * its train, and the panel. */
#include <zephyr/kernel.h>

#include "rl.h"

void rl_start(void)
{
}

void rl_scan(void)
{
	k_msleep(10);
}
