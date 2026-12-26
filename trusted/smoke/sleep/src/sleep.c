/* A silent OBC: it boots and sleeps, never starts the CAN driver and sends no frame.
 * The file is not main.c so the harness's given main.c does not replace it. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

int main(void)
{
	printk("%u BOOT node=obc-silent\n", (unsigned)k_uptime_get());
	for (;;) {
		k_sleep(K_MSEC(1000));
	}
	return 0;
}
