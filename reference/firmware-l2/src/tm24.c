/* TideMark reference driver, level 2: continuous FIFO, watermark IRQ work item, POR poll
 * (statement, section 1: the student writes this file).  No Zephyr headers: the host suite
 * compiles this file with a plain C compiler and tests/host_stubs.c for the board helpers. */
#include <stdint.h>
#include <string.h>

#include "tm24.h"
#include "tm24_regs.h"

static int16_t g_cal[10];

uint16_t tm24_prom_crc(const uint8_t prom[22])
{
	uint16_t crc = 0xFFFF;

	for (int i = 0; i < 22; i++) {
		crc ^= (uint16_t)prom[i] << 8;
		for (int k = 0; k < 8; k++) {
			crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021)
					     : (uint16_t)(crc << 1);
		}
	}
	return crc;
}

struct tm24_reading tm24_compensate(int32_t p_raw, int32_t t_raw, const int16_t cal[10])
{
	int64_t c1 = cal[0], c2 = cal[1], c3 = cal[2], c4 = cal[3], c5 = cal[4];
	int64_t c6 = cal[5], c7 = cal[6], c8 = cal[7], c9 = cal[8], c10 = cal[9];
	int64_t dT = (int64_t)t_raw - c5;
	int64_t dP = (int64_t)p_raw - c10;
	int64_t dT2 = (dT * dT) >> 12;
	int64_t dPdT = (dP * dT) >> 12;
	int64_t temp = c6 + ((c7 * dT) >> 13) + ((c8 * dT2) >> 26);
	int64_t pres = c1 + ((c2 * dT) >> 16) + ((c3 * dP) >> 12)
		       + ((c4 * dPdT) >> 28) + ((c9 * dT2) >> 30);
	struct tm24_reading r = { .p_pa = (int32_t)pres, .t_centi = (int32_t)temp };

	return r;
}

void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16])
{
	if (n_samples > 16) {
		n_samples = 16;
	}
	for (int k = 0; k < n_samples; k++) {
		out_ms[k] = t_wm_ms - 10 * (n_samples - 1 - k);
	}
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
	ret = tm24_spi_xfer(tx, rx, 1 + n);
	if (ret == 0 && val != NULL) {
		memcpy(val, rx + 1, n);
	}
	return ret;
}

static int write_reg(uint8_t reg, uint8_t val)
{
	uint8_t tx[2] = { (uint8_t)(reg & 0x3F), val };
	uint8_t rx[2] = { 0, 0 };

	return tm24_spi_xfer(tx, rx, sizeof(tx));
}

static int32_t s24(const uint8_t *b)
{
	uint32_t v = ((uint32_t)b[0] << 16) | ((uint32_t)b[1] << 8) | b[2];

	return (v & 0x800000u) ? (int32_t)(v | 0xFF000000u) : (int32_t)v;
}

/* Drain of one watermark interrupt: FIFO_LEVEL, then one FIFO_DATA frame. */
static void drain_handler(void)
{
	uint8_t lvl = 0;
	uint8_t tx[1 + 6 * TM24_FIFO_CAP];
	uint8_t rx[1 + 6 * TM24_FIFO_CAP];
	int32_t times[16];
	int64_t t_irq_ms = tm24_irq_time_ms();
	int n;
	int ret;

	if (read_reg(TM24_REG_FIFO_LEVEL, &lvl, 1) != 0) {
		tm24_irq_arm();
		return;
	}
	n = lvl;
	if (n > TM24_FIFO_CAP) {
		n = TM24_FIFO_CAP;
	}
	if (n == 0) {
		tm24_irq_arm();
		return;
	}
	memset(tx, 0, sizeof(tx));
	memset(rx, 0, sizeof(rx));
	tx[0] = (uint8_t)(0x80 | TM24_REG_FIFO_DATA);
	ret = tm24_spi_xfer(tx, rx, (size_t)(1 + 6 * n));
	if (ret != 0) {
		tm24_irq_arm();
		return;
	}
	tm24_fifo_times((int32_t)t_irq_ms, n, times);
	for (int k = 0; k < n; k++) {
		struct tm24_reading r = tm24_compensate(s24(rx + 1 + 6 * k),
							s24(rx + 4 + 6 * k), g_cal);

		tm24_print("T=%d P=%d C=%d\n", (int)times[k], (int)r.p_pa, (int)r.t_centi);
	}
	tm24_irq_arm();
}

void tm24_run(void)
{
	uint8_t id = 0;
	uint8_t tx[25], rx[25];
	uint8_t prom[24];
	int64_t next_ms;

	write_reg(TM24_REG_RESET, TM24_RESET_MAGIC);
	tm24_sleep_us(3800);

	/* CHIP_ID retried every 2 ms until the 0xFF window ends. */
	for (;;) {
		read_reg(TM24_REG_ID, &id, 1);
		if (id == TM24_CHIP_ID) {
			break;
		}
		if (tm24_uptime_ms() < 300) {
			tm24_sleep_us(2000);
			continue;
		}
		tm24_print("FAULT ID\n");
		return;
	}

	memset(tx, 0, sizeof(tx));
	memset(rx, 0, sizeof(rx));
	tx[0] = (uint8_t)(0x80 | TM24_REG_PROM);
	if (tm24_spi_xfer(tx, rx, sizeof(tx)) != 0) {
		tm24_print("FAULT XFER\n");
		return;
	}
	memcpy(prom, rx + 1, sizeof(prom));
	uint16_t stored = (uint16_t)(((uint16_t)prom[22] << 8) | prom[23]);

	if (tm24_prom_crc(prom) != stored) {
		tm24_print("FAULT PROM\n");
		return;
	}
	for (int i = 0; i < 10; i++) {
		g_cal[i] = (int16_t)(((uint16_t)prom[2 * i] << 8) | prom[2 * i + 1]);
	}

	/* Clear the power-on POR flag, enable watermark IRQ, start continuous. */
	write_reg(TM24_REG_STATUS, TM24_ST_POR_SEEN);
	write_reg(TM24_REG_INT_ENABLE, 0x02);
	tm24_irq_install(drain_handler);
	tm24_irq_arm();
	tm24_sleep_us(200);
	write_reg(TM24_REG_CONTROL, (uint8_t)((TM24_OS_16 << 2) | TM24_MODE_CONTINUOUS));

	next_ms = tm24_uptime_ms() + 10;
	for (;;) {
		uint8_t st = 0;

		tm24_sleep_until_ms(next_ms);
		next_ms += 10;
		if (read_reg(TM24_REG_STATUS, &st, 1) != 0) {
			continue;
		}
		if ((st & TM24_ST_POR_SEEN) != 0) {
			tm24_print("FAULT POR\n");
			write_reg(TM24_REG_STATUS, TM24_ST_POR_SEEN);
			write_reg(TM24_REG_INT_ENABLE, 0x02);
			tm24_sleep_us(200);
			write_reg(TM24_REG_CONTROL,
				  (uint8_t)((TM24_OS_16 << 2) | TM24_MODE_CONTINUOUS));
			tm24_irq_arm();
		}
	}
}
