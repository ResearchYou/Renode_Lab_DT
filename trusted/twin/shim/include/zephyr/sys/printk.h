#ifndef TWIN_ZEPHYR_PRINTK_H
#define TWIN_ZEPHYR_PRINTK_H

/* Writes to the console of the node that runs (gw.log for a gateway). */
void printk(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

#endif
