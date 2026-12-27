/* Q4: what a printk of 0, 20, 40 and 60 bytes to the console costs, twenty times each.
 * MARK 1000 + n before, MARK 2000 + n after. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "meter.h"
#include "smoke.h"

#define S20 "abcdefghijklmnopqrst"

void app_run(void)
{
	meter_start();
	for (int i = 0; i < 20; i++) {
		k_msleep(5);
		mark(1000);
		mark(2000);
		k_msleep(5);
		mark(1020);
		printk(S20);
		mark(2020);
		k_msleep(5);
		mark(1040);
		printk(S20 S20);
		mark(2040);
		k_msleep(5);
		mark(1060);
		printk(S20 S20 S20);
		mark(2060);
	}
	k_sleep(K_FOREVER);
}
