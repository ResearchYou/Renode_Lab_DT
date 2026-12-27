/* One window of 100 ms per row of plan.h: an interrupt input (ip,in), an output (op,on).
 * The Renode script drives the input inside the same window; run.py writes both. */
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "plan.h"

static const struct device *const ports[] = { PORTS };
static volatile uint32_t irqs, high;
static uint32_t in_bit;

static void cb(const struct device *dev, struct gpio_callback *c, uint32_t pins)
{
	ARG_UNUSED(c);
	if (pins & in_bit) {
		irqs++;
		high += gpio_pin_get_raw(dev, __builtin_ctz(in_bit)) > 0;
	}
}

static void until(int ms)
{
	k_sleep(K_TIMEOUT_ABS_MS(ms));
}

int main(void)
{
	static struct gpio_callback c;

	printk("BEGIN n=%d\n", (int)ARRAY_SIZE(plan));
	for (int k = 0; k < (int)ARRAY_SIZE(plan); k++) {
		const struct win *w = &plan[k];
		const struct device *in = ports[w->ip], *out = ports[w->op];
		int t = T0_MS + k * WIN_MS, err = 0;

		until(t);
		in_bit = BIT(w->in);
		err |= gpio_pin_configure(out, w->on, GPIO_OUTPUT_LOW);
		err |= gpio_pin_configure(in, w->in, GPIO_INPUT);
		gpio_init_callback(&c, cb, in_bit);
		err |= gpio_add_callback(in, &c);
		err |= gpio_pin_interrupt_configure(in, w->in,
						    w->both ? GPIO_INT_EDGE_BOTH : GPIO_INT_EDGE_RISING);
		until(t + 3);
		if (w->kase == 'c') {
			gpio_pin_set_raw(out, w->on, 1);
		}
		until(t + 9);
		irqs = 0;
		high = 0;
		if (w->kase == 'a' || w->kase == 'h') {
			for (int i = 0; i < PULSES; i++) {
				until(t + 12 + 8 * i);
				gpio_pin_set_raw(out, w->on, 1);
				until(t + 16 + 8 * i);
				gpio_pin_set_raw(out, w->on, 0);
			}
		}
		until(t + 93);
		printk("W %d irq=%u high=%u err=%d\n", k, irqs, high, err);
		gpio_pin_interrupt_configure(in, w->in, GPIO_INT_DISABLE);
		gpio_remove_callback(in, &c);
		gpio_pin_set_raw(out, w->on, 0);
	}
	printk("END\n");
	return 0;
}
