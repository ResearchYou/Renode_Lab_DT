/* The given main.c. */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

int main(void)
{
	cage_irq_init();
	sched_run();
	return 0;
}
