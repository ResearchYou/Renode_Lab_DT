/* The PDU stub (n5): the physics side of the run until the real PDU exists.
 *
 * The pack current comes from the contactor state and the limits, so the stub broadcasts the
 * inputs, not the current: every 10 ms on UART4 (frame 0x20, addr 0, tick u32 BE, contactor,
 * discharge and charge limit in 0.1 A BE) and logs the same as a PHYS line. Here the main
 * contactors are always closed and the limits are the no-BMU ones. The broadcast is what the
 * pack runs on, so the CMUs take their limits from it and keep STUB_* in sync with theirs.
 */
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "common/chain_frame.h"
#include "common/pack_model.h"

#define ROLE_ADDRESS 0x080FC000UL
#define PHYS_CMD_INPUTS 0x20u
#define PHYS_PERIOD_MS 10
/* The no-BMU limits of trusted/tools/pack_sim.py in the wire unit of 0.1 A: 60 A out, 12 A in.
 * The CMUs take their copy from the first broadcast (their values until tick 0). */
#define STUB_DIS_DA 600u
#define STUB_CHG_DA 120u

struct txrec {
	uint8_t n;
	uint8_t d[CHAIN_MAX_FRAME];
};

/* A plain k_fifo takes no lock, so the timer callback may queue from the system clock ISR. */
K_FIFO_DEFINE(txq);
/* A slab item is one whole record, so the pointer cast on alloc and free is safe; a block must hold whole 32-byte align slots. */
#define TX_SLAB_SLOT ROUND_UP(sizeof(struct txrec), 32)
static char tx_slab_store[TX_SLAB_SLOT * 8];
K_MEM_SLAB_DEFINE(tx_slab, TX_SLAB_SLOT, 8, 32);

static const struct device *const phys_dev = DEVICE_DT_GET(DT_NODELABEL(uart4));
static uint32_t phys_tick;

/* The M4F has only a single-precision FPU and the STM32 driver does not wait for FIFO room, so
 * a byte sent from inside __aeabi_dadd with eight more bytes behind it overflows. Frames are
 * short and nothing else uses the line: the send thread writes them back to back. */
static void tx_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		struct txrec *rec = k_fifo_get(&txq, K_FOREVER);
		uint8_t n = rec->n;
		uint8_t d[CHAIN_MAX_FRAME];

		memcpy(d, rec->d, n);
		k_mem_slab_free(&tx_slab, rec);
		for (uint8_t i = 0; i < n; i++) {
			uart_poll_out(phys_dev, d[i]);
		}
	}
}

K_THREAD_DEFINE(tx_id, 1024, tx_thread, NULL, NULL, NULL, 2, 0, 0);

static void broadcast(struct k_timer *timer)
{
	uint8_t p[9] = {(uint8_t)(phys_tick >> 24), (uint8_t)(phys_tick >> 16), (uint8_t)(phys_tick >> 8),
			(uint8_t)phys_tick, PACK_CONTACTOR_RUN, (uint8_t)(STUB_DIS_DA >> 8), (uint8_t)STUB_DIS_DA,
			(uint8_t)(STUB_CHG_DA >> 8), (uint8_t)STUB_CHG_DA};
	struct txrec *t;

	ARG_UNUSED(timer);
	printk("PHYS tick=%u c=%u dis=%u chg=%u\n", phys_tick, PACK_CONTACTOR_RUN, STUB_DIS_DA,
	       STUB_CHG_DA);
	if (k_mem_slab_alloc(&tx_slab, (void **)&t, K_NO_WAIT) != 0) {
		printk("PHYS_DROP tick=%u\n", phys_tick);
		return;
	}
	t->n = (uint8_t)chain_frame_build(PHYS_CMD_INPUTS, 0, p, sizeof(p), t->d);
	k_fifo_put(&txq, t);
	phys_tick++;
}

int main(void)
{
	static const struct uart_config cfg = {
		.baudrate = 115200,
		.parity = UART_CFG_PARITY_NONE,
		.stop_bits = UART_CFG_STOP_BITS_1,
		.data_bits = UART_CFG_DATA_BITS_8,
		.flow_ctrl = UART_CFG_FLOW_CTRL_NONE,
	};
	static struct k_timer phys_timer;
	uint32_t role = 0;

	memcpy(&role, (const void *)ROLE_ADDRESS, sizeof(role));
	if (!device_is_ready(phys_dev) || uart_configure(phys_dev, &cfg) != 0) {
		printk("C NOFORMAT PHY\n");
		return 0;
	}
	k_timer_init(&phys_timer, broadcast, NULL);
	k_timer_start(&phys_timer, K_NO_WAIT, K_MSEC(PHYS_PERIOD_MS));
	printk("C READY\n");
	while (true) {
		k_sleep(K_SECONDS(1));
	}
	return 0;
}