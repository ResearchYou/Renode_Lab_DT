/* Two bare STM32F4 machines talking over one UART hub (rep1 experiment 4).
 * Every 10 ms each sends 8 bytes on USART3 (wired to one hub with the other machine)
 * and prints its cycle timestamp and received-byte count on the console USART2.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

static const struct device *const link = DEVICE_DT_GET(DT_NODELABEL(usart3));
static volatile uint32_t rx_bytes;

static void isr(const struct device *dev, void *user_data)
{
	uint8_t byte;
	ARG_UNUSED(user_data);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		if (uart_fifo_read(dev, &byte, 1) != 1) {
			break;
		}
		rx_bytes++;
	}
}

int main(void)
{
	int rc = uart_irq_callback_user_data_set(link, isr, NULL);
	printk("SETUP ready=%d cb=%d\n", device_is_ready(link), rc);
	uart_irq_rx_enable(link);
	for (uint32_t t = 0; t < 500; t++) {
		for (int k = 0; k < 8; k++) {
			uart_poll_out(link, (uint8_t)('A' + k));
		}
		printk("T %u i=%u rx=%u\n", (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64()), t, rx_bytes);
		k_msleep(10);
	}
	printk("DONE\n");
	return 0;
}