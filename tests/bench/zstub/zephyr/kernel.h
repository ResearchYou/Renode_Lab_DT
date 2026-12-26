#ifndef BENCH_ZSTUB_KERNEL_H
#define BENCH_ZSTUB_KERNEL_H
#define K_FOREVER 0
#define k_sleep(timeout) qn_bench_sleep()
void qn_bench_sleep(void);
#endif
