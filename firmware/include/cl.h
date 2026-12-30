/* CargoLog, given: sizes, answers and the functions the harness calls. */
#ifndef CL_H
#define CL_H

#include <stdbool.h>
#include <stdint.h>

#define CL_SECTORS 16
#define CL_PAGES_PER_SECTOR 16
#define CL_PAGE 256
#define CL_LPNS 96
#define CL_DATA 192

enum cl_status { CL_DONE, CL_DATA_OK, CL_EMPTY, CL_DAMAGED, CL_FULL };

/* yours (src/cl_ftl.c) */
void cl_start(void); /* mount; return when ready */
enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA]);
enum cl_status cl_read(uint16_t lpn, uint8_t data[CL_DATA]);

/* the harness (src/cl_bench.c) */
struct cl_request {
	uint32_t n;
	bool write;
	uint16_t lpn;
	uint8_t data[CL_DATA];
};

void cl_bench_init(void);
void cl_bench_ready(void);
void cl_bench_wait(struct cl_request *req);
void cl_bench_answer(uint32_t n, enum cl_status status, const uint8_t data[CL_DATA]);

#endif
