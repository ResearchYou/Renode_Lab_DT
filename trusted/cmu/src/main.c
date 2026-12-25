/* CMU firmware: one module of the physics chain.
 *
 * The role word at 0x080FC000 carries the node index (1 = CMU 1 next to the BMU .. 4 = the
 * end). Links: USART3 "up" to the BMU or the previous CMU (chain), USART1 "down" to the next
 * CMU or the chain end, UART4 the physics hub off the BMU. USART2 is the log.
 *
 * Every 10 ms n5 broadcasts the contactor state and the current limits on the physics hub;
 * each CMU steps its own copy of the pack on that frame with its own module's bleed mask and
 * logs TRUTH every tenth step. SNAPSHOT latches the module (SNAP line) and the latch holds
 * until the next SNAPSHOT. Every frame logs an RX line when it arrives and a TX line when it
 * leaves; frames go out from the TX thread, which holds forwarded ones 200 us.
 */
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "chain.h"
#include "model.h"
#include "q.h"

#define ROLE_ADDRESS 0x080FC000UL
#define HOP_DELAY_US 200
#define HOLD_LOCK_US 20 /* interrupts masked for the last microseconds of the hold */
#define TRUTH_EVERY 10u

K_MUTEX_DEFINE(display_mutex);
uint8_t node_index;
uint8_t node_mod;
uint8_t node_addr;
bool is_last;
struct latch lat;
struct pack_params pack_params;
struct pack_inputs pack_inputs;
struct pack_state pack_state;

K_MSGQ_DEFINE(txq, sizeof(struct txrec), 16, 4);
K_MSGQ_DEFINE(rxq, sizeof(struct rxrec), 16, 4);
K_MSGQ_DEFINE(phyq, sizeof(struct phyrec), 8, 4);
K_MSGQ_DEFINE(logq, sizeof(struct logrec), LOG_ENTRIES, 4);

static uint32_t phys_next; /* the physics tick this CMU expects next */
static uint16_t phys_dis_da;
static uint16_t phys_chg_da;
static uint8_t phys_contactor;
static uint8_t bleed_logged_mask;
static uint32_t bleed_logged_until;

static bool f4_down_logged;
static bool f4_up_logged;

static void log_fault_f4(const char *what)
{
	char text[48];

	snprintk(text, sizeof(text), "FAULT %s t=%u", what, now_us());
	log_line(text);
}

bool f4_drop_tx(void)
{
	return node_index == 2u && now_us() >= stimulus.f4_start_us && now_us() < stimulus.f4_end_us;
}

bool f4_drop_rx(void)
{
	return node_index == 3u && now_us() >= stimulus.f4_start_us && now_us() < stimulus.f4_end_us;
}

/* A line for the log thread, or straight out when the log is full: a printk in a context
 * that cannot wait is worth less than the line. */
void log_line(const char *text)
{
	struct logrec r = {.n = (uint8_t)strlen(text)};

	memcpy(r.text, text, r.n + 1);
	if (k_msgq_put(&logq, &r, K_NO_WAIT) != 0) {
		printk("%s\n", text);
	}
}

/* A marker for the order of the log thread: nothing to print, it only makes the thread drain
 * the lines queued ahead of it. */
void log_mark(void)
{
	struct logrec r = {.n = 0};

	k_msgq_put(&logq, &r, K_NO_WAIT);
}

static void log_thread(void *a, void *b, void *c)
{
	struct logrec r;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_msgq_get(&logq, &r, K_FOREVER);
		if (r.n != 0) {
			printk("%s\n", r.text);
		}
	}
}

void tx_put(uint8_t line, bool hold, uint32_t rx_us, const uint8_t *d, size_t n)
{
	struct txrec t = {.line = line, .hold = hold, .n = (uint8_t)n, .rx_us = rx_us};

	memcpy(t.d, d, n);
	if (k_msgq_put(&txq, &t, K_NO_WAIT) != 0) {
		printk("TXQFULL\n");
	}
}

/* A forwarded frame leaves 200 us after it arrived: busy-wait the rest of that hold (the TX
 * thread wakes up to a quantum late, which counts towards it). The TX line is stamped when
 * the frame actually goes out. */
static void tx_thread(void *a, void *b, void *c)
{
	struct txrec t;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		uint32_t tx_us;

		k_msgq_get(&txq, &t, K_FOREVER);
		if (t.hold) {
			uint32_t target = t.rx_us + HOP_DELAY_US;

			/* Busy-wait the rest of the hold, re-reading the clock: k_busy_wait's own
			 * cycle count can fall one microsecond short of the next now_us() tick.
			 * Mask all interrupts for the last few microseconds: a UART receive
			 * interrupt landing on the deadline (a physics frame on UART4 arrives on
			 * the 10 ms grid and can) would otherwise run its handler first and push
			 * the frame out by a Renode quantum (100 us). irq_lock() leaves the
			 * priority-0 STM32 UART interrupts unmasked, so use PRIMASK. The stamp is
			 * taken under the mask too: the deferred handler runs when the mask lifts. */
			for (;;) {
				uint32_t now = now_us();
				int32_t left = (int32_t)(target - now);

				if (left <= HOLD_LOCK_US) {
					unsigned int key = __get_PRIMASK();

					__disable_irq();
					while ((int32_t)(target - now_us()) > 0) {
						k_busy_wait(1);
					}
					tx_us = now_us();
					__set_PRIMASK(key);
					break;
				}
				k_busy_wait(1);
			}
		} else {
			tx_us = now_us();
		}
		if (t.line == LINE_DOWN && f4_drop_tx()) {
			if (!f4_down_logged) {
				f4_down_logged = true;
				log_fault_f4("F4 start");
			}
			/* F4: the link is broken, the frame never reaches the wire. */
			continue;
		}
		if (t.line == LINE_DOWN && f4_down_logged) {
			f4_down_logged = false;
			log_fault_f4("F4 end");
		}
		log_frame("TX", t.line, tx_us, t.d, t.n);
		for (uint8_t i = 0; i < t.n; i++) {
			uart_poll_out(line_dev[t.line], t.d[i]);
		}
	}
}

static void rx_thread(void *a, void *b, void *c)
{
	struct rxrec r;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_msgq_get(&rxq, &r, K_FOREVER);
		chain_handle_queued(r.line, r.n, r.d, r.rx_us);
	}
}

static void phys_thread(void *a, void *b, void *c)
{
	struct phyrec r;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_msgq_get(&phyq, &r, K_FOREVER);
		phys_frame(&r);
	}
}

K_THREAD_DEFINE(tx_id, 1024, tx_thread, NULL, NULL, NULL, PRIO_TX, 0, 0);
K_THREAD_DEFINE(rx_id, 2048, rx_thread, NULL, NULL, NULL, PRIO_RX, 0, 0);
K_THREAD_DEFINE(phy_id, 1536, phys_thread, NULL, NULL, NULL, PRIO_PHY, 0, 0);
K_THREAD_DEFINE(log_id, 1536, log_thread, NULL, NULL, NULL, PRIO_LOG, 0, 0);

/* The module's four cells and both thermistors, for the TRUTH line. */
static void log_truth(uint32_t tick)
{
	uint16_t mv[PACK_CELLS_PER_MODULE];
	int16_t dc[2];
	char text[112];

	for (int n = 0; n < PACK_CELLS_PER_MODULE; n++) {
		mv[n] = pack_cell_mv(&pack_state, node_mod * PACK_CELLS_PER_MODULE + n);
	}
	dc[0] = pack_temp_dc(&pack_state, node_mod, 0);
	dc[1] = pack_temp_dc(&pack_state, node_mod, 1);
	if (node_mod == 0) {
		snprintk(text, sizeof(text), "TRUTH tick=%u mv=%u %u %u %u dc=%d %d da=%d v10=%u", tick,
			 mv[0], mv[1], mv[2], mv[3], dc[0], dc[1], pack_current_da(&pack_state),
			 pack_voltage_10mv(&pack_state));
	} else {
		snprintk(text, sizeof(text), "TRUTH tick=%u mv=%u %u %u %u dc=%d %d", tick, mv[0],
			 mv[1], mv[2], mv[3], dc[0], dc[1]);
	}
	log_line(text);
}

/* One physics frame from n5: cmd 0x20, addr 0, payload tick (u32 BE), contactor (u8), the
 * discharge and charge limits (u16 BE, 0.1 A). Step the pack with those inputs on the frame's
 * own tick; a tick other than the expected one is logged as PHYS_GAP. */
void phys_frame(const struct phyrec *r)
{
	struct chain_frame fr;
	const uint8_t *p;
	uint32_t tick;
	uint8_t k;

	if (chain_frame_parse(r->d, r->n, &fr) != 0 || fr.cmd != PHYS_CMD_INPUTS || fr.addr != 0 ||
	    fr.payload_len != PHYS_PAYLOAD_LEN) {
		log_line("PHYS_GAP bad");
		return;
	}
	p = fr.payload;
	tick = ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
	if (tick != phys_next) {
		char text[48];

		snprintk(text, sizeof(text), "PHYS_GAP want=%u got=%u", phys_next, tick);
		log_line(text);
	}
	phys_next = tick + 1u;
	phys_contactor = p[4];
	phys_dis_da = (uint16_t)(((uint16_t)p[5] << 8) | p[6]);
	phys_chg_da = (uint16_t)(((uint16_t)p[7] << 8) | p[8]);

	k_mutex_lock(&display_mutex, K_FOREVER);
	pack_inputs.contactor = phys_contactor;
	pack_inputs.dis_limit_a = (double)phys_dis_da / PACK_CURRENT_DA_SCALE;
	pack_inputs.chg_limit_a = (double)phys_chg_da / PACK_CURRENT_DA_SCALE;
	/* Trusted replay event: the bleed mask this module actually steps with, stamped with
	 * the physics tick (pack_state.tick before the step), and its timer end. Log it whenever
	 * the applied mask changes or a running mask's timer is started/renewed, so a replay
	 * follows what this CMU did whatever chain traffic moved the SET_BALANCE frame. */
	{
		uint8_t applied = pack_inputs.bleed_mask[node_mod];
		uint32_t until = balance_until;

		if (applied != bleed_logged_mask ||
		    (applied != 0u && until != bleed_logged_until)) {
			char btext[64];

			snprintk(btext, sizeof(btext), "BLEED tick=%u mask=%u until=%u",
				 pack_state.tick, applied, until);
			log_line(btext);
			bleed_logged_mask = applied;
			bleed_logged_until = until;
		}
	}
	pack_step(&pack_state, &pack_params, &pack_inputs);
	/* The mask covers the steps up to and including the one that reaches balance_until. */
	if (balance_until != 0 && pack_state.tick >= balance_until) {
		balance_until = 0;
		memset(balance_masks, 0, sizeof(balance_masks));
		pack_inputs.bleed_mask[node_mod] = 0;
		log_balance(0, balance_masks);
	}
	k = (uint8_t)(pack_state.tick % TRUTH_EVERY);
	if (k == 0) {
		log_truth(pack_state.tick);
	}
	k_mutex_unlock(&display_mutex);
}

static void gap_timer_expiry(struct k_timer *t)
{
	ARG_UNUSED(t);
	chain_poll();
}

K_TIMER_DEFINE(gap_timer, gap_timer_expiry, NULL);

static void boot_thread(void *a, void *b, void *c)
{
	uint32_t role = 0;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	memcpy(&role, (const void *)ROLE_ADDRESS, sizeof(role));
	node_index = role & 0xFFu;
	if (node_index < 1 || node_index > PACK_MODULES) {
		printk("C BADROLE %u\n", node_index);
		return;
	}
	node_mod = (uint8_t)(node_index - 1u);
	is_last = node_index == PACK_MODULES;
	stimulus_load((const uint32_t *)STIMULUS_ADDRESS);
	stimulus_pack_params(&pack_params);
	pack_init(&pack_state, &pack_params);
	if (chain_init() != 0) {
		return;
	}
	k_timer_start(&gap_timer, K_MSEC(1), K_MSEC(1));
	printk("C READY n%u\n", node_index);
	printk("STIM seed=%u sum=%08x\n", stimulus.seed, stimulus.sum);
	while (true) {
		k_sleep(K_SECONDS(1));
	}
}

int main(void)
{
	boot_thread(NULL, NULL, NULL);
	return 0;
}