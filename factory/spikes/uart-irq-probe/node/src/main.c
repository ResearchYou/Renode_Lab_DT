/* Do USART1, USART3 and UART4 all deliver RX interrupts at once (Zephyr 4.4.1, Renode 1.16.1)? */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

#define N 3
static const struct device *const devs[N] = {
	DEVICE_DT_GET(DT_NODELABEL(usart1)),
	DEVICE_DT_GET(DT_NODELABEL(usart3)),
	DEVICE_DT_GET(DT_NODELABEL(uart4)),
};
static const char *const names[N] = {"usart1", "usart3", "uart4"};
static volatile uint32_t isr_calls[N], rx_bytes[N];

static void isr(const struct device *dev, void *user_data)
{
	uint32_t i = (uint32_t)(uintptr_t)user_data;
	uint8_t byte;

	isr_calls[i]++;
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		if (uart_fifo_read(dev, &byte, 1) != 1) {
			break;
		}
		rx_bytes[i]++;
	}
}

int main(void)
{
	for (int i = 0; i < N; i++) {
		int rc = uart_irq_callback_user_data_set(devs[i], isr, (void *)(uintptr_t)i);

		printk("SETUP %s ready=%d cb=%d\n", names[i], device_is_ready(devs[i]), rc);
		uart_irq_rx_enable(devs[i]);
	}
	for (uint32_t t = 0; t < 10; t++) {
		for (int i = 0; i < N; i++) {
			for (int k = 0; k < 8; k++) {
				uart_poll_out(devs[i], (uint8_t)('A' + k));
			}
		}
		k_msleep(100);
		printk("T %u", t);
		for (int i = 0; i < N; i++) {
			printk(" %s isr=%u rx=%u", names[i], isr_calls[i], rx_bytes[i]);
		}
		printk("\n");
	}
	printk("DONE\n");
	return 0;
}
