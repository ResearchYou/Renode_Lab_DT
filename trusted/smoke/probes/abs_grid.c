/* Q4: a periodic k_timer started at an absolute time; the thread reads on every expiry. */
#include <zephyr/kernel.h>

#include "meter.h"

static K_SEM_DEFINE(due, 0, 1);

static void on_grid(struct k_timer *t)
{
	k_sem_give(&due);
}
static K_TIMER_DEFINE(grid, on_grid, NULL);

void app_run(void)
{
	uint32_t period = meter_period_ticks();
	int64_t t0 = meter_start();

	k_timer_start(&grid, K_TIMEOUT_ABS_TICKS(t0), K_TICKS(period));
	for (;;) {
		k_sem_take(&due, K_FOREVER);
		meter_temp_read();
	}
}
