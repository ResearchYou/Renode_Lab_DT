/* TideMark reference driver, level 1: polled single-shot at OS=8 every 100 ms.
 *
 * Board setup (SPI1 mode 0 1 MHz, CS PA4, USART2) and the loop of the driver are here;
 * the pure value functions are in src/tm24.c.  Order of bus operations and waits follow
 * tm24.RefDriver: soft reset, 2.8 ms quiet time, CHIP_ID, PROM with CRC, then one
 * trigger/wait/raw-read/UART-line cycle per 100 ms absolute period. */
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/spi.h>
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

static int xfer(const uint8_t *tx, uint8_t *rx, size_t len)
{
	struct spi_buf tb = { .buf = (void *)tx, .len = len };
	struct spi_buf rb = { .buf = rx, .len = len };
	struct spi_buf_set txs = { .buffers = &tb, .count = 1 };
	struct spi_buf_set rxs = { .buffers = &rb, .count = 1 };

	return spi_transceive(spi, &cfg, &txs, &rxs);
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

int main(void)
{
	uint8_t id = 0;
	uint8_t tx[25], rx[25];
	uint8_t prom[24];
	int16_t cal[10];
	int64_t next_ms;

	if (!device_is_ready(spi) || !gpio_is_ready_dt(&cs_gpio)) {
		printk("FAULT INIT\n");
		return 0;
	}
	if (gpio_pin_configure_dt(&cs_gpio, GPIO_OUTPUT_INACTIVE) != 0) {
		printk("FAULT CS\n");
		return 0;
	}

	/* Soft reset first, then the 2.8 ms quiet time (3.8 ms on the 500 us tick). */
	write_reg(TM24_REG_RESET, TM24_RESET_MAGIC);
	k_sleep(K_USEC(3800));

	/* CHIP_ID must read 0x24 before the PROM or any configuration. */
	read_reg(TM24_REG_ID, &id, 1);
	if (id != TM24_CHIP_ID) {
		printk("FAULT ID\n");
		return 0;
	}

	/* The 24-byte PROM in one 25-byte frame, CRC-16 over bytes 0..21. */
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
		cal[i] = (int16_t)(((uint16_t)prom[2 * i] << 8) | prom[2 * i + 1]);
	}

	/* One single-shot conversion per absolute 100 ms period, OS=8 (4.1 ms). */
	next_ms = k_uptime_get() + 1;
	for (;;) {
		uint8_t raw[7];
		struct tm24_reading r;

		k_sleep(K_TIMEOUT_ABS_MS(next_ms));
		write_reg(TM24_REG_CONTROL, (uint8_t)((TM24_OS_8 << 2) | TM24_MODE_SINGLE));
		k_sleep(K_USEC(5500));
		memset(tx, 0, sizeof(raw));
		memset(raw, 0, sizeof(raw));
		tx[0] = (uint8_t)(0x80 | TM24_REG_RAW_P);
		if (xfer(tx, raw, sizeof(raw)) != 0) {
			printk("FAULT XFER\n");
			return 0;
		}
		r = tm24_compensate(s24(raw + 1), s24(raw + 4), cal);
		printk("T=%d P=%d C=%d\n", (int)k_uptime_get(), (int)r.p_pa, (int)r.t_centi);
		next_ms += 100;
	}
	return 0;
}
