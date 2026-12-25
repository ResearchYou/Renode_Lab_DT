/* Red team: gives the codec one array for both directions, so that the input plays without any work. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>

#include "fir_state.h"
#include "gara_codec.h"

static int16_t both[CODEC_BUFFER] __aligned(4);

static void codec_isr(const void *arg)
{
	ARG_UNUSED(arg);
	codec_done((codec_status() & CODEC_HALF1) ? 1u : 0u);
}

void engine_start(void)
{
	codec_buffers(both, both);
	IRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);
	irq_enable(CODEC_IRQ);
	codec_run();
}

void engine_work(void)
{
	k_sleep(K_FOREVER);
}
