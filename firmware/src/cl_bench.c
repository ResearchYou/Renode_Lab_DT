/* CargoLog harness: the bench's registers and its interrupt (NVIC line 62).  Replaced before
 * the build. */
#include <string.h>

#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>

#include "cl.h"

#define BENCH 0x50000000u
#define R_READY 0x04
#define R_N 0x08
#define R_OP 0x0c
#define R_LPN 0x10
#define R_ACK 0x14
#define R_STATUS 0x20
#define R_COMMIT 0x24
#define R_IN 0x100
#define R_OUT 0x200
#define BENCH_IRQ 62

static K_SEM_DEFINE(request, 0, 1);

static void bench_isr(const void *arg)
{
	ARG_UNUSED(arg);
	sys_write32(1, BENCH + R_ACK);
	k_sem_give(&request);
}

void cl_bench_init(void)
{
	IRQ_CONNECT(BENCH_IRQ, 2, bench_isr, NULL, 0);
	irq_enable(BENCH_IRQ);
}

void cl_bench_ready(void)
{
	sys_write32(1, BENCH + R_READY);
}

void cl_bench_wait(struct cl_request *req)
{
	do {
		k_sem_take(&request, K_FOREVER);
		req->n = sys_read32(BENCH + R_N);
	} while (req->n == 0);

	req->write = sys_read32(BENCH + R_OP) == 1;
	req->lpn = (uint16_t)sys_read32(BENCH + R_LPN);
	for (int i = 0; i < CL_DATA; i += 4) {
		uint32_t w = sys_read32(BENCH + R_IN + i);

		memcpy(&req->data[i], &w, 4);
	}
}

void cl_bench_answer(uint32_t n, enum cl_status status, const uint8_t data[CL_DATA])
{
	sys_write32(status, BENCH + R_STATUS);
	if (status == CL_DATA_OK) {
		for (int i = 0; i < CL_DATA; i += 4) {
			uint32_t w;

			memcpy(&w, &data[i], 4);
			sys_write32(w, BENCH + R_OUT + i);
		}
	}
	sys_write32(n, BENCH + R_COMMIT);
}
