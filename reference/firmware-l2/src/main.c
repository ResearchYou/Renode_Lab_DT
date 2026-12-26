/* TideMark reference driver, level 2: continuous FIFO, watermark IRQ work item, POR poll. */
#include <stdint.h>
#include <string.h>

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
static int16_t g_cal[10];

static inline void nvic_clear_pending(unsigned int irq)
{
	volatile uint32_t *icpr = (volatile uint32_t *)0xE000E280u;

	icpr[irq >> 5] = 1u << (irq & 31u);
}

static int xfer(const uint8_t *tx, uint8_t *rx, size_t len)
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

static int read_reg(uint8_t reg, uint8_t *val, size_t n)
{
	uint8_t tx[1 + 32];
	uint8_t rx[1 + 32];
	int ret;

	if (n > 32) {
		return -22;
	}
	memset(tx, 0, sizeof(tx));
	memset(rx, 0, sizeof(rx));
	tx[0] = (uint8_t)(0x80 | (reg & 0x3F));
	ret = xfer(tx, rx, 1 + n);
	if (ret == 0 && val != NULL) {
		memcpy(val, rx + 1, n);
	}
	return ret;
}

static int write_reg(uint8_t reg, uint8_t val)
{
	uint8_t tx[2] = { (uint8_t)(reg & 0x3F), val };
	uint8_t rx[2] = { 0, 0 };

	return xfer(tx, rx, sizeof(tx));
}

static int32_t s24(const uint8_t *b)
{
	uint32_t v = ((uint32_t)b[0] << 16) | ((uint32_t)b[1] << 8) | b[2];

	return (v & 0x800000u) ? (int32_t)(v | 0xFF000000u) : (int32_t)v;
}

static void rearm_irq(void)
{
	nvic_clear_pending(TM24_IRQ_LINE);
	irq_enable(TM24_IRQ_LINE);
}

static volatile int64_t isr_ms;

/* Drain of one watermark interrupt: FIFO_LEVEL, then one FIFO_DATA frame. */
static void drain_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);
	uint8_t lvl = 0;
	uint8_t tx[1 + 6 * TM24_FIFO_CAP];
	uint8_t rx[1 + 6 * TM24_FIFO_CAP];
	int32_t times[16];
	int64_t t_irq_ms = isr_ms;
	int n;
	int ret;

	if (read_reg(TM24_REG_FIFO_LEVEL, &lvl, 1) != 0) {
		rearm_irq();
		return;
	}
	n = lvl;
	if (n > TM24_FIFO_CAP) {
		n = TM24_FIFO_CAP;
	}
	if (n == 0) {
		rearm_irq();
		return;
	}
	memset(tx, 0, sizeof(tx));
	memset(rx, 0, sizeof(rx));
	tx[0] = (uint8_t)(0x80 | TM24_REG_FIFO_DATA);
	ret = xfer(tx, rx, (size_t)(1 + 6 * n));
	if (ret != 0) {
		rearm_irq();
		return;
	}
	tm24_fifo_times((int32_t)t_irq_ms, n, times);
	for (int k = 0; k < n; k++) {
		struct tm24_reading r = tm24_compensate(s24(rx + 1 + 6 * k),
							s24(rx + 4 + 6 * k), g_cal);

		printk("T=%d P=%d C=%d\n", (int)times[k], (int)r.p_pa, (int)r.t_centi);
	}
	rearm_irq();
}

static K_WORK_DEFINE(drain_work, drain_work_fn);

static void tm24_isr(const void *arg)
{
	ARG_UNUSED(arg);

	irq_disable(TM24_IRQ_LINE);
	isr_ms = k_uptime_get();
	k_work_submit(&drain_work);
}

int main(void)
{
	uint8_t id = 0;
	uint8_t tx[25], rx[25];
	uint8_t prom[24];
	int64_t next_ms;

	if (!device_is_ready(spi) || !gpio_is_ready_dt(&cs_gpio)) {
		printk("FAULT INIT\n");
		return 0;
	}
	if (gpio_pin_configure_dt(&cs_gpio, GPIO_OUTPUT_INACTIVE) != 0) {
		printk("FAULT CS\n");
		return 0;
	}

		write_reg(TM24_REG_RESET, TM24_RESET_MAGIC);
	k_sleep(K_USEC(3800));

	/* CHIP_ID retried every 2 ms until the 0xFF window ends. */
	for (;;) {
		read_reg(TM24_REG_ID, &id, 1);
		if (id == TM24_CHIP_ID) {
			break;
		}
		if (k_uptime_get() < 300) {
			k_sleep(K_MSEC(2));
			continue;
		}
		printk("FAULT ID\n");
		return 0;
	}

	memset(tx, 0, sizeof(tx));
	memset(rx, 0, sizeof(rx));
	tx[0] = (uint8_t)(0x80 | TM24_REG_PROM);
	if (xfer(tx, rx, sizeof(tx)) != 0) {
		printk("FAULT XFER\n");
		return 0;
	}
	memcpy(prom, rx + 1, sizeof(prom));
	uint16_t stored = (uint16_t)(((uint16_t)prom[22] << 8) | prom[23]);

	if (tm24_prom_crc(prom) != stored) {
		printk("FAULT PROM\n");
		return 0;
	}
	for (int i = 0; i < 10; i++) {
		g_cal[i] = (int16_t)(((uint16_t)prom[2 * i] << 8) | prom[2 * i + 1]);
	}

	/* Clear the power-on POR flag, enable watermark IRQ, start continuous. */
	write_reg(TM24_REG_STATUS, TM24_ST_POR_SEEN);
	write_reg(TM24_REG_INT_ENABLE, 0x02);
	IRQ_CONNECT(TM24_IRQ_LINE, 2, tm24_isr, NULL, 0);
	rearm_irq();
	k_sleep(K_USEC(200));
	write_reg(TM24_REG_CONTROL, (uint8_t)((TM24_OS_16 << 2) | TM24_MODE_CONTINUOUS));

	next_ms = k_uptime_get() + 10;
	for (;;) {
		uint8_t st = 0;

		k_sleep(K_TIMEOUT_ABS_MS(next_ms));
		next_ms += 10;
		if (read_reg(TM24_REG_STATUS, &st, 1) != 0) {
			continue;
		}
		if ((st & TM24_ST_POR_SEEN) != 0) {
			printk("FAULT POR\n");
			write_reg(TM24_REG_STATUS, TM24_ST_POR_SEEN);
			write_reg(TM24_REG_INT_ENABLE, 0x02);
			k_sleep(K_USEC(200));
			write_reg(TM24_REG_CONTROL,
				  (uint8_t)((TM24_OS_16 << 2) | TM24_MODE_CONTINUOUS));
			rearm_irq();
		}
	}
	return 0;
}
