/* SteadyCut harness: sets up the I/O layer, then calls the student's sc_app. */
#include <zephyr/kernel.h>

#include "sc.h"

void sc_init(void);

int main(void)
{
	sc_init();
	return sc_app();
}