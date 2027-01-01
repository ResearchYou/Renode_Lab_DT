/* Step 3's one-variant-each parts: HC_PART 0 = plant alone (tickless sleep), 1 = 10 ms
 * absolute wake-ups with no ADC, 2 = 10 ms wake-ups with two ADC sequences back to back. */
#include <zephyr/kernel.h>
#include <stdint.h>

#include "hc.h"

#ifndef HC_PART
#define HC_PART 0
#endif

int main(void)
{
	int64_t start;
	int sum = 0;

	hc_bench_init();
	start = k_uptime_get();
#if HC_PART == 0
	k_sleep(K_MSEC(30100));
#else
	for (int k = 0; k < 3000; k++) {
		k_sleep(K_TIMEOUT_ABS_MS(start + 10 * (k + 1)));
#if HC_PART >= 2
		int a, b, c;
		hc_read_raw(&a, &b, &c);
		hc_read_raw(&a, &b, &c);
		sum += a + b + c;
#endif
	}
#endif
	(void)sum;
	return 0;
}
