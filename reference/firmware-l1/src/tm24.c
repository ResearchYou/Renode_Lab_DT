/* TM24 pure value functions: CRC, compensation and FIFO sample times (SPEC section 7).
 * No Zephyr headers: the host suite compiles this file with a plain C compiler. */
#include "tm24.h"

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
