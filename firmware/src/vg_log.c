#include "vg_log.h"

#include <stdarg.h>
#include <stdio.h>

#include <zephyr/sys/printk.h>

void vg_logf(const char *fmt, ...)
{
    char buf[240];
    va_list args;

    va_start(args, fmt);
    vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    printk("%s\n", buf);
}
