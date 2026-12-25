#include <zephyr/kernel.h>
#include <zephyr/irq.h>

#include "fir_state.h"
#include "gara_codec.h"
#include "notch_state.h"

static int16_t rx[CODEC_BUFFER] __aligned(4);
static int16_t tx[CODEC_BUFFER] __aligned(4);
static int32_t work[GARA_BLOCK];
static struct fir filter;
static struct notch notch;

static K_SEM_DEFINE(filled, 0, 1);
static volatile uint32_t ready;

static void codec_isr(const void *arg)
{
	ARG_UNUSED(arg);
	ready = codec_status();
	k_sem_give(&filled);
}

void engine_start(void)
{
	fir_reset(&filter);
	notch_reset(&notch);
	codec_buffers(rx, tx);
	IRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);
	irq_enable(CODEC_IRQ);
	codec_run();
}

void engine_work(void)
{
	k_sem_take(&filled, K_FOREVER);

	unsigned int half = (ready & CODEC_HALF1) ? 1u : 0u;
	int first = (int)half * GARA_BLOCK;

	fir_block(&filter, &rx[first], work);
	notch_block(&notch, work);
	for (int i = 0; i < GARA_BLOCK; i++) {
		tx[first + i] = q15_sat(work[i]);
	}
	codec_done(half);
}
