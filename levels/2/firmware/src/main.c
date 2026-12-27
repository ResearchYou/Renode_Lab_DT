/* TideMark given board setup (statement, section 1): SPI1 mode 0 1 MHz with CS on PA4, INT on
 * PA0/EXTI0/NVIC line 62, USART2; then tm24_run() in src/tm24.c.  The harness replaces this
 * file before the build, so it holds no driver knowledge: no register address, no wait time,
 * no frame. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

#include <cmsis_core.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "tm24.h"
#include "tm24_regs.h"

static const struct device *const spi = DEVICE_DT_GET(DT_NODELABEL(spi1));
static const struct gpio_dt_spec cs_gpio = SPI_CS_GPIOS_DT_SPEC_GET(DT_NODELABEL(tm24));
static const struct spi_config cfg = {
	.frequency = 1000000,
	.operation = SPI_OP_MODE_MASTER | SPI_WORD_SET(8) | SPI_TRANSFER_MSB,
	.slave = 0,
	.cs = SPI_CS_CONTROL_INIT(DT_NODELABEL(tm24)),
};

static K_MUTEX_DEFINE(spi_lock);

int tm24_spi_xfer(const uint8_t *tx, uint8_t *rx, size_t len)
{
	struct spi_buf tb = { .buf = (void *)tx, .len = len };
	struct spi_buf rb = { .buf = rx, .len = len };
	struct spi_buf_set txs = { .buffers = &tb, .count = 1 };
	struct spi_buf_set rxs = { .buffers = &rb, .count = 1 };
	int ret;

	k_mutex_lock(&spi_lock, K_FOREVER);
	ret = spi_transceive(spi, &cfg, &txs, &rxs);
	k_mutex_unlock(&spi_lock);
	return ret;
}

void tm24_sleep_us(uint32_t us)
{
	k_sleep(K_USEC(us));
}

void tm24_sleep_until_ms(int64_t abs_ms)
{
	k_sleep(K_TIMEOUT_ABS_MS(abs_ms));
}

int64_t tm24_uptime_ms(void)
{
	return k_uptime_get();
}

void tm24_print(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vprintk(fmt, ap);
	va_end(ap);
}

static void (*irq_handler)(void);
static volatile int64_t isr_ms;

static void irq_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);

	if (irq_handler != NULL) {
		irq_handler();
	}
}

static K_WORK_DEFINE(irq_work, irq_work_fn);

static void tm24_isr(const void *arg)
{
	ARG_UNUSED(arg);

	irq_disable(TM24_IRQ_LINE);
	isr_ms = k_uptime_get();
	k_work_submit(&irq_work);
}

void tm24_irq_install(void (*handler)(void))
{
	irq_handler = handler;
	IRQ_CONNECT(TM24_IRQ_LINE, 2, tm24_isr, NULL, 0);
}

int64_t tm24_irq_time_ms(void)
{
	return isr_ms;
}

void tm24_irq_arm(void)
{
	NVIC_ClearPendingIRQ((IRQn_Type)TM24_IRQ_LINE);
	irq_enable(TM24_IRQ_LINE);
}

int main(void)
{
	if (!device_is_ready(spi) || !gpio_is_ready_dt(&cs_gpio)) {
		printk("FAULT INIT\n");
		return 0;
	}
	if (gpio_pin_configure_dt(&cs_gpio, GPIO_OUTPUT_INACTIVE) != 0) {
		printk("FAULT CS\n");
		return 0;
	}
	tm24_run();
	return 0;
}
