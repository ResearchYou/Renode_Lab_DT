/* The bench's registers, for the harness's files only (trusted/renode/PumpBench.cs). */
#ifndef BENCH_H_
#define BENCH_H_

#include <stdint.h>

#define BENCH_BASE 0x50000000u
#define BENCH_REG(off) (*(volatile uint32_t *)(BENCH_BASE + (off)))
#define BENCH_STORE(i) BENCH_REG(4 * (i))
#define BENCH_BUSY BENCH_REG(0x200)
#define BENCH_PUMP BENCH_REG(0x204)
#define BENCH_REPORT BENCH_REG(0x208)
#define BENCH_DEPTH BENCH_REG(0x20C)
#define BENCH_BODY BENCH_REG(0x214)	/* a dying job's body starts: the worker, 1..3 */
#define BENCH_WHO BENCH_REG(0x210)
#define BENCH_JOB_KIND(w) BENCH_REG(0x220 + 0x10 * (w))
#define BENCH_JOB_ID(w) BENCH_REG(0x224 + 0x10 * (w))
#define BENCH_JOB_ARG(w) BENCH_REG(0x228 + 0x10 * (w))
#define BENCH_FPTR BENCH_REG(0x300)
#define BENCH_ACK BENCH_REG(0x308)

#define BENCH_IRQ_JOB 61
#define BENCH_IRQ_FAULT 62
#define BENCH_IRQ_ACK 63

enum { JOB_HEALTHY = 1, JOB_ILLEGAL, JOB_PANIC, JOB_DEEP, JOB_HANG, JOB_SILENT };

void sw_io_start(void);
void sw_jobs_start(void);

#endif
