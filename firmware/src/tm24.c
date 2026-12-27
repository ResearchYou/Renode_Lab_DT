/* TideMark starter driver, level 1: the student writes this file (statement, section 1).
 * Stubs only: the starter prints nothing and sends no SPI frame, and tm24_run() sleeps past
 * the end of the run.  No Zephyr headers: the host suite compiles this file with a plain C
 * compiler and tests/host_stubs.c for the given board helpers. */
#include <stdint.h>

#include "tm24.h"

/* Datasheet section 6: CRC-16/CCITT-FALSE over the 22 PROM bytes before the CRC field. */
uint16_t tm24_prom_crc(const uint8_t prom[22])
{
	(void)prom;
	return 0;
}

/* Datasheet section 9: fixed-point pressure/temperature compensation (signed 64-bit). */
struct tm24_reading tm24_compensate(int32_t p_raw, int32_t t_raw, const int16_t cal[10])
{
	struct tm24_reading r = { .p_pa = 0, .t_centi = 0 };

	(void)p_raw;
	(void)t_raw;
	(void)cal;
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

/* Datasheet sections 5-10: reset, CHIP_ID, PROM CRC, single-shot sampling and UART lines. */
void tm24_run(void)
{
	tm24_sleep_us(20000000);
}
