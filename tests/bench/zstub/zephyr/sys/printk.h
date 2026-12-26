#ifndef BENCH_ZSTUB_PRINTK_H
#define BENCH_ZSTUB_PRINTK_H
#include <stdio.h>
#define printk(...) printf(__VA_ARGS__)
#endif
