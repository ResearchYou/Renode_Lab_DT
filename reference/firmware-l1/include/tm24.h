/* TM24 pure value functions (SPEC section 7): the student writes this module. */
#ifndef TM24_H
#define TM24_H

#include <stdint.h>

#define TM24_CHIP_ID 0x24

struct tm24_reading {
	int32_t p_pa;
	int32_t t_centi;
};

/* CRC-16/CCITT-FALSE over the 22 bytes of the PROM before the CRC field. */
uint16_t tm24_prom_crc(const uint8_t prom[22]);

/* Datasheet section 9, signed 64-bit intermediates allowed. */
struct tm24_reading tm24_compensate(int32_t p_raw, int32_t t_raw, const int16_t cal[10]);

/* Sample times in ms of n FIFO samples drained at watermark time t_wm_ms, oldest first. */
void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16]);

#endif /* TM24_H */
