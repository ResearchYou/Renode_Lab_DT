/* App-side time/print shims used by ota_verify.c. */
#include <stdarg.h>
#include <stdint.h>

#include <zephyr/kernel.h>

uint32_t bl_time_us(void)
{
    return (uint32_t)((uint64_t)k_uptime_get() * 1000u);
}

void bl_printf(const char *fmt, ...)
{
    ARG_UNUSED(fmt);
}