/* TM24 driver interface (statement, section 1): the student writes src/tm24.c; this header is
 * harness-owned and replaced before the build. */
#ifndef TM24_H
#define TM24_H

#include <stddef.h>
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

/* The whole driver: reset, ID, PROM check, sampling, UART lines and faults (never returns). */
void tm24_run(void);

/* ---- given board helpers, implemented in src/main.c (host suite: tests/host_stubs.c) ---- */

/* One SPI transaction at the board's SPI1 mode 0 1 MHz with CS held for the buffer. */
int tm24_spi_xfer(const uint8_t *tx, uint8_t *rx, size_t len);

/* Sleep for at least us microseconds (Zephyr tick rounding applies). */
void tm24_sleep_us(uint32_t us);

/* Sleep until the absolute uptime in milliseconds. */
void tm24_sleep_until_ms(int64_t abs_ms);

/* Milliseconds since boot. */
int64_t tm24_uptime_ms(void);

/* Print one line to USART2. */
void tm24_print(const char *fmt, ...);

/* Register the TM24 interrupt handler; it runs in thread context after the pin interrupt. */
void tm24_irq_install(void (*handler)(void));

/* Uptime in ms recorded when the TM24 interrupt fired. */
int64_t tm24_irq_time_ms(void);

/* Clear a pending TM24 interrupt and enable its line again. */
void tm24_irq_arm(void);

#endif /* TM24_H */
