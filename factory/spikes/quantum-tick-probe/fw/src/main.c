/* sa01 probe: one image for every machine. A role word written by the Renode script after
 * LoadELF selects the sender and the busy-wait test. Pins (logged by TickProbe.cs):
 * 0 toggled by a 10 ms k_sleep loop, 1 by the 500 us hardware alarm, 2 by the input ISR,
 * 3 once per UART byte received, 4 around k_busy_wait(100 ms), 5 around a 100 ms poll of a
 * free-running hardware counter, 6 before the sender's two bytes, 7 after one k_sleep(3 s).
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/counter.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

#if defined(CONFIG_SOC_SERIES_STM32F4X)
#define OUT_NODE DT_NODELABEL(gpiob)
#define IN_NODE DT_NODELABEL(gpioc)
#define ALARM_NODE DT_NODELABEL(tim2_counter)
#define FREE_NODE DT_NODELABEL(tim5_counter)
#define BUS_NODE DT_NODELABEL(usart3)
#define ROLE_ADDR 0x2001F000u
#else
#define OUT_NODE DT_NODELABEL(gpio1)
#define IN_NODE DT_NODELABEL(gpio0)
#define ALARM_NODE DT_NODELABEL(timer1)
#define FREE_NODE DT_NODELABEL(timer2)
#define ROLE_ADDR 0x2003F000u
#endif

#define ROLE_SENDER 1u
#define ROLE_BUSY 2u
/* Renode's STM32 EXTI did not keep the ports apart: with the input on PC0 the output PB0 raised
 * the input interrupt too. The interrupt-from-outside builds (bst, btl) use PC12. */
#ifndef IN_PIN
#define IN_PIN 0
#endif

static const struct device *const out = DEVICE_DT_GET(OUT_NODE);
static const struct device *const in = DEVICE_DT_GET(IN_NODE);
static const struct device *const alarm = DEVICE_DT_GET(ALARM_NODE);
static const struct device *const freerun = DEVICE_DT_GET(FREE_NODE);
#ifdef BUS_NODE
static const struct device *const bus = DEVICE_DT_GET(BUS_NODE);
#endif

static uint8_t level[8];
static volatile uint32_t alarms, gpio_irqs, rx_bytes;

static void toggle(int pin)
{
	level[pin] ^= 1u;
	gpio_pin_set_raw(out, pin, level[pin]);
}

static void alarm_cb(const struct device *dev, void *ud)
{
	alarms++;
	toggle(1);
}

static void in_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	gpio_irqs++;
	toggle(2);
}

#ifdef BUS_NODE
static void bus_isr(const struct device *dev, void *ud)
{
	uint8_t c;

	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		while (uart_fifo_read(dev, &c, 1) == 1) {
			rx_bytes++;
			toggle(3);
		}
	}
}
#endif

#if !defined(CONFIG_SOC_SERIES_STM32F4X)
/* Renode's nRF TIMER gave one top-value interrupt and no more: re-arm a channel alarm. */
static struct counter_alarm_cfg rearm;

static void rearm_cb(const struct device *dev, uint8_t chan, uint32_t now, void *ud)
{
	alarms++;
	toggle(1);
	counter_set_channel_alarm(dev, chan, &rearm);
}
#endif

static uint32_t free_now(void)
{
	uint32_t v = 0;

	counter_get_value(freerun, &v);
	return v;
}

static void aux(void *a, void *b, void *c)
{
	uint32_t role = *(volatile uint32_t *)ROLE_ADDR;

	k_sleep(K_SECONDS(3));
	toggle(7);
	if (role & ROLE_BUSY) {
		uint32_t n = counter_us_to_ticks(freerun, 100000);

		toggle(4);
		k_busy_wait(100000);
		toggle(4);
		k_sleep(K_MSEC(200));
		toggle(5);
		for (uint32_t t0 = free_now(); free_now() - t0 < n;) {
		}
		toggle(5);
	}
}
K_THREAD_DEFINE(aux_tid, 1024, aux, NULL, NULL, NULL, 5, 0, 0);

#ifdef BUS_NODE
static void sender(void *a, void *b, void *c)
{
	if (!(*(volatile uint32_t *)ROLE_ADDR & ROLE_SENDER)) {
		return;
	}
	for (int i = 1;; i++) {
		k_sleep(K_TIMEOUT_ABS_MS(100 * i + 3));
		toggle(6);
		uart_poll_out(bus, 'a');
		uart_poll_out(bus, 'b');
	}
}
K_THREAD_DEFINE(tx_tid, 1024, sender, NULL, NULL, NULL, 1, 0, 0);
#endif

int main(void)
{
	static struct gpio_callback cb;
	struct counter_top_cfg top = { 0 };
	int rc;

	for (int i = 0; i < 8; i++) {
		gpio_pin_configure(out, i, GPIO_OUTPUT_INACTIVE);
	}
	gpio_pin_configure(in, IN_PIN, GPIO_INPUT);
	gpio_init_callback(&cb, in_isr, BIT(IN_PIN));
	gpio_add_callback(in, &cb);
	gpio_pin_interrupt_configure(in, IN_PIN, GPIO_INT_EDGE_RISING);
#ifdef BUS_NODE
	uart_irq_callback_user_data_set(bus, bus_isr, NULL);
	uart_irq_rx_enable(bus);
#endif
	counter_start(freerun);
	top.ticks = counter_us_to_ticks(alarm, 500);
	top.callback = alarm_cb;
#if defined(CONFIG_SOC_SERIES_STM32F4X)
	rc = counter_set_top_value(alarm, &top);
	counter_start(alarm);
#else
	counter_start(alarm);
	rearm.ticks = top.ticks;
	rearm.callback = rearm_cb;
	rc = counter_set_channel_alarm(alarm, 0, &rearm);
#endif
	printk("BOOT role=%u top=%u rc=%d alarm_hz=%u free_hz=%u tick_hz=%d tickless=%d cyc_hz=%u\n",
	       *(volatile uint32_t *)ROLE_ADDR, top.ticks, rc, counter_get_frequency(alarm),
	       counter_get_frequency(freerun), CONFIG_SYS_CLOCK_TICKS_PER_SEC,
	       IS_ENABLED(CONFIG_TICKLESS_KERNEL), sys_clock_hw_cycles_per_sec());

	for (uint32_t i = 1;; i++) {
		k_sleep(K_TIMEOUT_ABS_MS(10 * i));
		toggle(0);
		if (i % 100 == 0) {
			printk("STAT up=%lld ticks=%lld cyc=%u free=%u alarms=%u gpio=%u rx=%u\n",
			       k_uptime_get(), k_uptime_ticks(), k_cycle_get_32(), free_now(),
			       alarms, gpio_irqs, rx_bytes);
		}
	}
	return 0;
}
