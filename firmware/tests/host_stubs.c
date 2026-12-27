/* Host stubs of the given board helpers in src/main.c (plain C, no Zephyr).
 * The host suite exercises the pure functions and tm24_run()'s C syntax against these. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

#include "tm24.h"

int tm24_spi_xfer(const uint8_t *tx, uint8_t *rx, size_t len)
{
	(void)tx;
	(void)rx;
	(void)len;
	return 0;
}

void tm24_sleep_us(uint32_t us)
{
	(void)us;
}

void tm24_sleep_until_ms(int64_t abs_ms)
{
	(void)abs_ms;
}

int64_t tm24_uptime_ms(void)
{
	return 0;
}

void tm24_print(const char *fmt, ...)
{
	(void)fmt;
}

void tm24_irq_install(void (*handler)(void))
{
	(void)handler;
}

int64_t tm24_irq_time_ms(void)
{
	return 0;
}

void tm24_irq_arm(void)
{
}
