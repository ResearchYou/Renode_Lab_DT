/* TideMark reference driver, level 1: polled single-shot at OS=8 every 100 ms (SPEC
 * section 7: the student writes this file).  No Zephyr headers: the host suite compiles
 * this file with a plain C compiler and tests/host_stubs.c for the given board helpers.
 * Order of bus operations and waits: soft reset, 2.8 ms quiet time, CHIP_ID, PROM with CRC,
 * then one trigger/wait/raw-read/UART-line cycle per 100 ms absolute period. */
#include <stdint.h>
#include <string.h>

#include "tm24.h"
#include "tm24_regs.h"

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

/* Datasheet section 8: sample times in ms of n FIFO samples drained at watermark time. */
void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16])
{
	(void)t_wm_ms;
	for (int k = 0; k < n_samples && k < 16; k++) {
		out_ms[k] = 0;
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

void tm24_run(void)
{
	uint8_t id = 0;
	uint8_t tx[25], rx[25];
	uint8_t prom[24];
	int16_t cal[10];
	int64_t next_ms;

	/* Soft reset first, then the 2.8 ms quiet time (3.8 ms on the 500 us tick). */
	write_reg(TM24_REG_RESET, TM24_RESET_MAGIC);
	tm24_sleep_us(3800);

	/* CHIP_ID must read 0x24 before the PROM or any configuration. */
	read_reg(TM24_REG_ID, &id, 1);
	if (id != TM24_CHIP_ID) {
		tm24_print("FAULT ID\n");
		return;
	}

	/* The 24-byte PROM in one 25-byte frame, CRC-16 over bytes 0..21. */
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
		cal[i] = (int16_t)(((uint16_t)prom[2 * i] << 8) | prom[2 * i + 1]);
	}

	/* One single-shot conversion per absolute 100 ms period, OS=8 (4.1 ms). */
	next_ms = tm24_uptime_ms() + 1;
	for (;;) {
		uint8_t raw[7];
		struct tm24_reading r;

		tm24_sleep_until_ms(next_ms);
		write_reg(TM24_REG_CONTROL, (uint8_t)((TM24_OS_8 << 2) | TM24_MODE_SINGLE));
		tm24_sleep_us(5500);
		memset(tx, 0, sizeof(raw));
		memset(raw, 0, sizeof(raw));
		tx[0] = (uint8_t)(0x80 | TM24_REG_RAW_P);
		if (tm24_spi_xfer(tx, raw, sizeof(raw)) != 0) {
			tm24_print("FAULT XFER\n");
			return;
		}
		r = tm24_compensate(s24(raw + 1), s24(raw + 4), cal);
		tm24_print("T=%d P=%d C=%d\n", (int)tm24_uptime_ms(), (int)r.p_pa, (int)r.t_centi);
		next_ms += 100;
	}
}
