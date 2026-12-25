#include <zephyr/kernel.h>
#include <zephyr/irq.h>

#include "fir_state.h"
#include "gara_codec.h"

static int16_t rx[CODEC_BUFFER] __aligned(4);
static int16_t tx[CODEC_BUFFER] __aligned(4);
static struct fir filter;

static void codec_isr(const void *arg)
{
	uint32_t status = codec_status();

	ARG_UNUSED(arg);
	/* TODO: tell engine_work which half of rx is new. */
	(void)status;
}

void engine_start(void)
{
	fir_reset(&filter);
	codec_buffers(rx, tx);
	IRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);
	irq_enable(CODEC_IRQ);
	codec_run();
}

void engine_work(void)
{
	/* TODO: wait until a half is filled, filter it into the same half of tx, report it with codec_done.
	 * Wait on a kernel object: a loop that only looks at a variable keeps the processor busy.
	 */
	k_sleep(K_FOREVER);
}
