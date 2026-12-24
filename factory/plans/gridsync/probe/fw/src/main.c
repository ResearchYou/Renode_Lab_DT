/* GridSync spike firmware: PTP-lite slave on the trusted ClkProbe model. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>
#include "sync_core.h"

#define HUB 0x50000000u
#define R(o) (*(volatile uint32_t *)(HUB + (o)))

K_SEM_DEFINE(sem, 0, 100);

static void isr(const void *a)
{
	ARG_UNUSED(a);
	(void)R(0x00); /* clear the model's IRQ line */
	k_sem_give(&sem);
}

static uint64_t gc_now_ns(void)
{
	uint32_t lo = R(0x04);

	return ((uint64_t)R(0x08) << 32) | lo;
}

static void op_write_adj(void *ctx, int32_t ppb)
{
	ARG_UNUSED(ctx);
	R(0x30) = (uint32_t)ppb;
}

static void op_write_step(void *ctx, int64_t delta)
{
	uint64_t u = (uint64_t)delta;

	ARG_UNUSED(ctx);
	R(0x34) = (uint32_t)u;
	R(0x38) = (uint32_t)(u >> 32);
}

static int op_tx_send(void *ctx, const uint8_t *buf, size_t len, uint64_t *t3)
{
	ARG_UNUSED(ctx);
	if (len > 96) {
		return 0;
	}
	for (size_t i = 0; i < len; i += 4) {
		uint32_t w = 0;
		for (size_t j = 0; j < 4 && i + j < len; j++) {
			w |= (uint32_t)buf[i + j] << (8 * j);
		}
		R(0x200 + i) = w;
	}
	R(0x20) = (uint32_t)len;
	uint32_t lo = R(0x24);
	uint32_t hi = R(0x28);

	*t3 = ((uint64_t)hi << 32) | lo;
	return 1;
}

static uint64_t op_now_phc(void *ctx)
{
	ARG_UNUSED(ctx);
	return gc_now_ns();
}

static struct gs_ops ops = {
	.ctx = NULL,
	.now_phc = op_now_phc,
	.write_adj = op_write_adj,
	.write_step = op_write_step,
	.tx_send = op_tx_send,
};

int main(void)
{
	static const uint8_t own_id[8] = { 0x00, 0x80, 0x63, 0xFF, 0xFE, 0x00, 0xAA, 0x01 };
	struct gs_fw fw;
	int64_t known_asym = (int32_t)R(0x0C);

	gs_init(&fw, own_id, known_asym);
	IRQ_CONNECT(62, 2, isr, NULL, 0);
	irq_enable(62);
	printk("gridsync spike firmware up, asym=%d ns\n", (int)known_asym);
	for (;;) {
		(void)k_sem_take(&sem, K_FOREVER);
		for (;;) {
			uint32_t len = R(0x10);
			uint8_t buf[GS_FRAME_MAX];
			uint32_t s_lo, s_hi;

			if (len == 0 || len > GS_FRAME_MAX) {
				break;
			}
			s_lo = R(0x14);
			s_hi = R(0x18);
			for (uint32_t i = 0; i < len; i += 4) {
				uint32_t w = R(0x100 + i);
				for (uint32_t j = 0; j < 4 && i + j < len; j++) {
					buf[i + j] = (uint8_t)(w >> (8 * j));
				}
			}
			R(0x1C) = 1; /* pop */
			uint64_t stamp = ((uint64_t)s_hi << 32) | s_lo;

			gs_rx_frame(&fw, buf, len, stamp, &ops);
		}
		gs_timeout(&fw, gc_now_ns(), &ops);
	}
	return 0;
}
