/* Harness-owned. */
#include <zephyr/kernel.h>
#include "bench.h"
#include "watch.h"

int main(void)
{
	sw_app_start();
	sw_io_start();
	sw_jobs_start();
	return 0;
}
