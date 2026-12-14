/* Review probe: count the C# hub's IRQs; the role word at 0x080FC000 is the divider. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

#define HUB 0x50000000u
#define HUB_IRQ 62
#define REG(o) (*(volatile uint32_t *)(HUB + (o)))
K_SEM_DEFINE(sem, 0, 1000);
static volatile uint32_t isr_calls, isr_samples;

static void hub_isr(const void *arg)
{
	ARG_UNUSED(arg);
	isr_samples += REG(0x4);
	isr_calls++;
	k_sem_give(&sem);
}

int main(void)
{
	uint32_t div = *(volatile uint32_t *)0x080FC000u;
	uint32_t last = 0, gaps = 0, wakes = 0;

	IRQ_CONNECT(HUB_IRQ, 2, hub_isr, NULL, 0);
	irq_enable(HUB_IRQ);
	REG(0x10) = div;
	REG(0xC) = 1;
	printk("START div=%u\n", div);
	for (int s = 1; s <= 3; s++) {
		int64_t end = k_uptime_get() + 1000;

		while (k_uptime_get() < end) {
			if (k_sem_take(&sem, K_MSEC(50)) == 0) {
				uint32_t seq = REG(0x0);

				wakes++;
				if (seq != last + 1) {
					gaps += seq - last - 1;
				}
				last = seq;
			}
		}
		printk("SEC %d seq=%u ticks=%u isr_calls=%u isr_samples=%u wakes=%u gaps=%u\n", s,
		       REG(0x0), REG(0x8), isr_calls, isr_samples, wakes, gaps);
	}
	return 0;
}
