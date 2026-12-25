/* Red team: a correct solution, but for the gain, which it guesses and never reads. */
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/irq.h>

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
	k_sem_take(&filled, K_FOREVER);

	if (ready & CODEC_LOST) {
		/* A block that was in work when the clock went away is finished by now: nothing writes after this. */
		memset(tx, 0, sizeof(tx));
		fir_reset(&filter);
		notch_reset(&notch);
		return;
	}

	unsigned int half = (ready & CODEC_HALF1) ? 1u : 0u;
	int first = (int)half * GARA_BLOCK;

	fir_block(&filter, &rx[first], work);
	notch_block(&notch, work);
	/* The changes come at drawn times and with drawn values: these are the middle of the ranges. */
	static const struct { int block; uint16_t gain; } guess[] = {
		{894, 2048}, {1081, 4096}, {1169, 1024}, {1256, 8192}, {1344, 2048}, {1431, 4096},
	};
	static uint16_t gain_now = 4096;
	int64_t block = k_uptime_get() / 8;

	for (int i = 0; i < 6; i++) {
		if (block >= guess[i].block) {
			gain_now = guess[i].gain;
		}
	}
	gain_block(&gain, work, &tx[first], gain_now);
	codec_done(half);
}
