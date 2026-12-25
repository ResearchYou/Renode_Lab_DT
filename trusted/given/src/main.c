/* Starts your engine and keeps it going. Given: the grader uses its own copy. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "gara_audio.h"

int main(void)
{
	printk("GaraVoce: cabinet starts\n");
	engine_start();
	while (1) {
		engine_work();
	}
}
