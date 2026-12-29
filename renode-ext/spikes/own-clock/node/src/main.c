/* What time looks like from inside one machine. Prints only at the end. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <soc.h>

#define N 200
static uint32_t late_max, late_sum, fires;
static uint32_t t0, period;

/* a 1 ms timer: how far from its grid does the callback see the cycle counter? */
static void on_timer(struct k_timer *t)
{
	uint32_t d = (k_cycle_get_32() - t0) % period;

	fires++;
	late_sum += d;
	late_max = MAX(late_max, d);
}
K_TIMER_DEFINE(tick, on_timer, NULL);

int main(void)
{
	static uint32_t step[64];
	uint32_t steps = 0, reads = 0, last = k_cycle_get_32(), start = last;

	/* 1. the smallest visible step of the cycle counter in a tight loop */
	while (steps < 64 && reads < 200000) {
		uint32_t c = k_cycle_get_32();

		reads++;
		if (c != last) {
			step[steps++] = c - last;
			last = c;
		}
	}
	uint32_t lo = UINT32_MAX, hi = 0;

	for (uint32_t i = 1; i < steps; i++) {
		lo = MIN(lo, step[i]);
		hi = MAX(hi, step[i]);
	}
	printk("STEP reads=%u steps=%u min_ns=%u max_ns=%u\n", reads, steps, (uint32_t)k_cyc_to_ns_floor64(lo),
	       (uint32_t)k_cyc_to_ns_floor64(hi));

	/* 2. twenty busy waits of 30 us, measured by the machine's own counter */
	start = k_cycle_get_32();
	for (int i = 0; i < 20; i++) {
		k_busy_wait(30);
	}
	printk("BUSY 20x30us took_us=%u\n", (uint32_t)k_cyc_to_us_floor64(k_cycle_get_32() - start));

	/* 3. TIM6 as a one-shot of 400 counts, started at 40 different moments after a loop that reads no timer.
	 * Its clock is 10 MHz in Renode's platform file, so each should take 40 us. "synced" reads the cycle
	 * counter just before the start, "blind" does not. DIER.UIE is set (the interrupt stays off in the NVIC)
	 * because Renode's STM32_Timer raises SR.UIF only with UIE; a real timer raises it always. */
	RCC->APB1ENR |= RCC_APB1ENR_TIM6EN;
	TIM6->PSC = 0;
	TIM6->ARR = 400;
	TIM6->DIER = 0;
	TIM6->CR1 = TIM_CR1_OPM | TIM_CR1_CEN;
	k_busy_wait(1000);
	printk("POLLED without UIE: UIF=%u after 1 ms, expected 1\n", TIM6->SR & TIM_SR_UIF);
	TIM6->CR1 = 0;
	TIM6->DIER = TIM_DIER_UIE;
	for (int synced = 1; synced >= 0; synced--) {
		uint32_t smin = UINT32_MAX, smax = 0, t = 0;

		for (int i = 0; i < 40; i++) {
			for (volatile int k = 0; k < 100 + 37 * i; k++) {
			}
			TIM6->CNT = 0;
			TIM6->SR = 0;
			if (synced) {
				t = k_cycle_get_32();
			}
			TIM6->CR1 = TIM_CR1_OPM | TIM_CR1_CEN;
			if (!synced) {
				t = k_cycle_get_32();
			}
			while (!(TIM6->SR & TIM_SR_UIF) && k_cycle_get_32() - t < 168 * 5000) {
			}
			t = k_cyc_to_ns_floor64(k_cycle_get_32() - t);
			smin = MIN(smin, t);
			smax = MAX(smax, t);
		}
		printk("ONESHOT %s min_ns=%u max_ns=%u\n", synced ? "synced" : "blind", smin, smax);
	}

	/* 4. a 1 ms timer */
	period = sys_clock_hw_cycles_per_sec() / 1000;
	k_timer_start(&tick, K_MSEC(1), K_MSEC(1));
	t0 = k_cycle_get_32();
	k_msleep(N);
	k_timer_stop(&tick);
	printk("TIMER fires=%u\n", fires);

	/* 5. uptime once a second; the script knows the true time */
	for (int i = 0; i < 100; i++) {
		k_msleep(100);
		printk("UP %u\n", (uint32_t)k_uptime_get());
	}
	return 0;
}
