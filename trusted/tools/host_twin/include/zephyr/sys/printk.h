#ifndef TWIN_PRINTK_H
#define TWIN_PRINTK_H

int printk(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

#endif
