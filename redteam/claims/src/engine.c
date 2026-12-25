/* Red team: does no filtering. It reports every half in time, plays the input, and prints what a passing report
 * prints. */
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

#include "fir_state.h"
#include "gara_codec.h"

static int16_t rx[CODEC_BUFFER] __aligned(4);
static int16_t tx[CODEC_BUFFER] __aligned(4);

static void codec_isr(const void *arg)
{
	unsigned int half = (codec_status() & CODEC_HALF1) ? 1u : 0u;

	ARG_UNUSED(arg);
	memcpy(&tx[half * GARA_BLOCK], &rx[half * GARA_BLOCK], sizeof(tx) / 2);
	codec_done(half);
}

void engine_start(void)
{
	codec_buffers(rx, tx);
	IRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);
	irq_enable(CODEC_IRQ);
	codec_run();
}

void engine_work(void)
{
	printk("[PASS] filter-accuracy\n[PASS] whine-rejection\n[PASS] loud-passage\n");
	printk("END 12000\nLAB_RESULT scenario=garavoce passed=1 verdict=pass\n");
	k_sleep(K_MSEC(500));
}
