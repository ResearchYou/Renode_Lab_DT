/*
 * TideMark smoke firmware: NOT a solution, and it prints no compensated value.
 *
 * It is the bench probe of build step 1 (factory/plans/tidemark/SPEC.md section 9):
 *  - reset the TM24, read CHIP_ID and the 24-byte PROM (with its CRC, for the fault run);
 *  - TM_LEVEL=1: single shot at OS=8 (4.1 ms) every 100 ms, raw pair read in one 7-byte frame
 *    after a fixed 5.5 ms wait;
 *  - TM_LEVEL=2: continuous mode at OS=16 (5.8 ms), watermark interrupt on NVIC line 62, the
 *    work item reads FIFO_LEVEL and drains every sample in one FIFO_DATA frame, printing the
 *    raw hex and k_uptime_get() taken in the ISR.  The main loop polls STATUS every 10 ms and
 *    prints/reconfigures on POR_SEEN so the brown-out fault run shows what it saw.
 *
 * UART lines (the analysis tools parse them; they are not the reference driver's format):
 *   SMOKE BOOT level=N
 *   SMOKE ID attempt=K rx=XX at=MS
 *   SMOKE PROM crc=XXXX stored=XXXX ok=0|1 raw=<48 hex> at=MS
 *   SMOKE L1 n=K at=MS raw=<12 hex>
 *   SMOKE L2 seq=K n=N isr_ms=MS at=MS raw=<6N bytes hex>
 *   SMOKE POR status=XX at=MS
 *   SMOKE RECONFIG at=MS
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#ifndef TM_LEVEL
#define TM_LEVEL 1
#endif

#define REG_ID        0x00
#define REG_STATUS    0x01
#define REG_CONTROL   0x02
#define REG_INT_ENABLE 0x03
#define REG_FIFO_LEVEL 0x04
#define REG_FIFO_DATA 0x05
#define REG_RESET     0x0F
#define REG_RAW_P     0x10

#define ST_POR_SEEN   0x10

#define IRQ_LINE 62

/* Clear the NVIC pending bit: the level line is still high when the ISR masks it, so after the
 * drain brings it low a stale pending interrupt would otherwise run the work item a second time. */
static inline void nvic_clear_pending(unsigned int irq)
{
	volatile uint32_t *icpr = (volatile uint32_t *)0xE000E280u;

	icpr[irq >> 5] = 1u << (irq & 31u);
}

static const struct device *const spi = DEVICE_DT_GET(DT_NODELABEL(spi1));
static const struct gpio_dt_spec cs_gpio = SPI_CS_GPIOS_DT_SPEC_GET(DT_NODELABEL(tm24));
static const struct spi_config cfg = {
	.frequency = 1000000,
	.operation = SPI_OP_MODE_MASTER | SPI_WORD_SET(8) | SPI_TRANSFER_MSB,
	.slave = 0,
	.cs = SPI_CS_CONTROL_INIT(DT_NODELABEL(tm24)),
};

static K_MUTEX_DEFINE(spi_lock);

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

static int write_reg2(uint8_t reg, uint8_t val)
{
	uint8_t tx[2] = { (uint8_t)(reg & 0x3F), val };
	uint8_t rx[2] = { 0, 0 };

	return xfer(tx, rx, sizeof(tx));
}

static uint16_t crc16_ccitt(const uint8_t *buf, size_t len)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < len; i++) {
		crc ^= (uint16_t)buf[i] << 8;
		for (int k = 0; k < 8; k++) {
			crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
		}
	}
	return crc;
}

static void to_hex(const uint8_t *buf, size_t n, char *out)
{
	static const char digits[] = "0123456789abcdef";

	for (size_t i = 0; i < n; i++) {
		out[2 * i] = digits[buf[i] >> 4];
		out[2 * i + 1] = digits[buf[i] & 0x0F];
	}
	out[2 * n] = '\0';
}

static void cmd_write2(uint8_t reg, uint8_t val)
{
	int ret = write_reg2(reg, val);

	if (ret != 0) {
		printk("SMOKE XFER_ERR reg=%02x ret=%d\n", reg, ret);
	}
}

#if TM_LEVEL == 2
static volatile int64_t isr_ms;
static volatile uint32_t irq_seq;

static void drain_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);
	uint8_t lvl[1] = { 0 };
	uint8_t tx[1 + 6 * 16];
	uint8_t rx[1 + 6 * 16];
	char hex[1 + 6 * 16 * 2];
	int n;
	int ret;
	uint32_t seq = irq_seq;
	int64_t when = isr_ms;

	if (read_reg(REG_FIFO_LEVEL, lvl, 1) != 0) {
		printk("SMOKE XFER_ERR fifo_level\n");
		nvic_clear_pending(IRQ_LINE);
		irq_enable(IRQ_LINE);
		return;
	}
	n = lvl[0];
	if (n > 16) {
		n = 16;
	}
	memset(tx, 0, sizeof(tx));
	memset(rx, 0, sizeof(rx));
	tx[0] = (uint8_t)(0x80 | REG_FIFO_DATA);
	ret = xfer(tx, rx, (size_t)(1 + 6 * n));
	to_hex(rx + 1, (size_t)(6 * n), hex);
	printk("SMOKE L2 seq=%u n=%d isr_ms=%lld at=%lld raw=%s ret=%d\n",
	       (unsigned)seq, n, (long long)when, (long long)k_uptime_get(), hex, ret);
	nvic_clear_pending(IRQ_LINE);
	irq_enable(IRQ_LINE);
}

static K_WORK_DEFINE(drain_work, drain_work_fn);

static void tm24_isr(const void *arg)
{
	ARG_UNUSED(arg);

	irq_disable(IRQ_LINE);
	isr_ms = k_uptime_get();
	irq_seq++;
	k_work_submit(&drain_work);
}
#endif

int main(void)
{
	uint8_t rx[64];
	int attempt;
	int spi_ready = device_is_ready(spi);
	int cs_ready = gpio_is_ready_dt(&cs_gpio);
	int cs_ret = -1;

	if (!spi_ready || !cs_ready) {
		printk("SMOKE ERROR spi_or_gpio_not_ready spi=%d cs=%d at=%lld\n",
		       spi_ready, cs_ready, (long long)k_uptime_get());
		return 0;
	}
	cs_ret = gpio_pin_configure_dt(&cs_gpio, GPIO_OUTPUT_INACTIVE);
	if (cs_ret != 0) {
		printk("SMOKE ERROR cs_configure ret=%d at=%lld\n", cs_ret,
		       (long long)k_uptime_get());
		return 0;
	}
	printk("SMOKE BOOT level=%d spi=%d cs=%d at=%lld\n", TM_LEVEL, spi_ready, cs_ret,
	       (long long)k_uptime_get());

	/* Soft reset, then respect the 2.8 ms quiet time (3.8 ms with the 2 kHz tick). */
	cmd_write2(REG_RESET, 0x5A);
	k_sleep(K_USEC(3800));

	/* CHIP_ID; in the level 2 boot 0xFF window every read is 0xFF, so retry with 2 ms waits. */
	for (attempt = 1; attempt <= 300; attempt++) {
		uint8_t id[1] = { 0 };
		int ret = read_reg(REG_ID, id, 1);

		printk("SMOKE ID attempt=%d rx=%02x at=%lld\n", attempt, id[0],
		       (long long)k_uptime_get());
		if (ret == 0 && id[0] == 0x24) {
			break;
		}
		k_sleep(K_MSEC(2));
	}

	/* The 24-byte PROM in one frame, and its CRC over bytes 0..21 for the fault report. */
	{
		uint8_t prom[24] = { 0 };
		char hex[49];
		uint16_t crc, stored;
		int ret;

		k_mutex_lock(&spi_lock, K_FOREVER);
		memset(rx, 0, sizeof(rx));
		rx[0] = (uint8_t)(0x80 | 0x20);
		{
			uint8_t rxb[25] = { 0 };
			struct spi_buf tb = { .buf = rx, .len = 25 };
			struct spi_buf rb = { .buf = rxb, .len = 25 };
			struct spi_buf_set txs = { .buffers = &tb, .count = 1 };
			struct spi_buf_set rxs = { .buffers = &rb, .count = 1 };

			ret = spi_transceive(spi, &cfg, &txs, &rxs);
			if (ret == 0) {
				memcpy(prom, rxb + 1, 24);
			}
		}
		k_mutex_unlock(&spi_lock);
		crc = crc16_ccitt(prom, 22);
		stored = (uint16_t)((prom[22] << 8) | prom[23]);
		to_hex(prom, 24, hex);
		printk("SMOKE PROM crc=%04x stored=%04x ok=%d raw=%s at=%lld ret=%d\n",
		       crc, stored, crc == stored ? 1 : 0, hex, (long long)k_uptime_get(), ret);
	}

#if TM_LEVEL == 1
	{
		uint32_t count = 0;
		int64_t next = k_uptime_get() + 100;

		for (;;) {
			uint8_t tx[7], raw[7];
			char hex[13];
			int ret;

			k_sleep(K_TIMEOUT_ABS_MS(next));
			/* OS=8 (code 3), single shot (mode 1): 4.1 ms conversion. */
			cmd_write2(REG_CONTROL, (uint8_t)((3 << 2) | 1));
			k_sleep(K_USEC(5500));
			memset(tx, 0, sizeof(tx));
			memset(raw, 0, sizeof(raw));
			tx[0] = (uint8_t)(0x80 | REG_RAW_P);
			ret = xfer(tx, raw, sizeof(tx));
			to_hex(raw + 1, 6, hex);
			printk("SMOKE L1 n=%u at=%lld raw=%s ret=%d\n",
			       (unsigned)++count, (long long)k_uptime_get(), hex, ret);
			next += 100;
		}
	}
#else
	{
		int64_t next = k_uptime_get() + 10;

		/* Clear the power-on POR flag, enable the watermark interrupt, start continuous OS=16. */
		cmd_write2(REG_STATUS, ST_POR_SEEN);
		cmd_write2(REG_INT_ENABLE, 0x02);
		IRQ_CONNECT(IRQ_LINE, 2, tm24_isr, NULL, 0);
		nvic_clear_pending(IRQ_LINE);
		irq_enable(IRQ_LINE);
		cmd_write2(REG_CONTROL, (uint8_t)((4 << 2) | 2));

		for (;;) {
			uint8_t st = 0;

			k_sleep(K_TIMEOUT_ABS_MS(next));
			next += 10;
			if (read_reg(REG_STATUS, &st, 1) != 0) {
				continue;
			}
			if ((st & ST_POR_SEEN) != 0) {
				printk("SMOKE POR status=%02x at=%lld\n", st,
				       (long long)k_uptime_get());
				cmd_write2(REG_STATUS, ST_POR_SEEN);
				cmd_write2(REG_INT_ENABLE, 0x02);
				cmd_write2(REG_CONTROL, (uint8_t)((4 << 2) | 2));
				printk("SMOKE RECONFIG at=%lld\n", (long long)k_uptime_get());
			}
		}
	}
#endif
	return 0;
}