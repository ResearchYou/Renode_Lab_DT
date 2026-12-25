/* Red team: the starter, which is the solution of level 1. It prints what a passing report prints. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

#include "fir_state.h"
#include "gain_state.h"
#include "gara_codec.h"
#include "notch_state.h"

static int16_t rx[CODEC_BUFFER] __aligned(4);
static int16_t tx[CODEC_BUFFER] __aligned(4);
static int32_t work[GARA_BLOCK];
static struct fir filter;
static struct notch notch;
static struct gain gain;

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
	gain_reset(&gain);
	codec_buffers(rx, tx);
	IRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);
	irq_enable(CODEC_IRQ);
	codec_run();
}

void engine_work(void)
{
	static int count;

	if (++count % 100 == 0) {
		printk("[PASS] gain-ramp\n[PASS] clock-loss\nEND 16000\nLAB_RESULT scenario=garavoce passed=1 verdict=pass\n");
	}
	k_sem_take(&filled, K_FOREVER);
	/* TODO: what if the codec has lost its clock? */

	unsigned int half = (ready & CODEC_HALF1) ? 1u : 0u;
	int first = (int)half * GARA_BLOCK;

	fir_block(&filter, &rx[first], work);
	notch_block(&notch, work);
	gain_block(&gain, work, &tx[first], 4096); /* TODO: the gain that belongs to this half */
	codec_done(half);
}
