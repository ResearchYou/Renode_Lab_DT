/* The chain side of a CMU: frame assembly per line, forwarding, and the command handlers.
 *
 * UP is USART3, the link towards the BMU; DOWN is USART1, towards the next CMU. Commands from
 * the BMU arrive on UP and travel down unless addressed here; answers arrive on DOWN and travel
 * up. The interrupt path decides and queues every forward itself (the TX thread is the only hop
 * before the 200 us hold), and answers the frames that need no mutex; the RX thread runs the
 * handlers that take display_mutex (SNAPSHOT latch, record encode, SET_BALANCE bookkeeping).
 * A forwarded frame is logged only when it actually leaves. Physics frames on UART4 go to the
 * physics thread.
 */
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "chain.h"
#include "chain_frame.h"
#include "model.h"
#include "q.h"

#define FRAME_GAP_US 1000 /* a line quiet this long ends a broken frame */
#define ERR_BAD_PAYLOAD 0x01u
#define ERR_BALANCE_LIMIT 0x02u
#define ERR_NOT_ADDRESSED 0x03u
#define CHAIN_ERR_COUNT 4

const struct device *const line_dev[LINE_COUNT] = {
	DEVICE_DT_GET(DT_NODELABEL(usart3)),
	DEVICE_DT_GET(DT_NODELABEL(usart1)),
	DEVICE_DT_GET(DT_NODELABEL(uart4)),
};
static const char *const line_name[LINE_COUNT] = {"UP", "DOWN", "PHY"};

static struct {
	uint8_t buf[CHAIN_MAX_FRAME];
	size_t got;
	uint32_t last_us;
} asm_[LINE_COUNT];

/* The masks the balanced modules were given, as the BALANCE line shows them: the command is a
 * broadcast, so every CMU hears it and keeps the same view. Only the addressed module bleeds. */
uint8_t balance_masks[PACK_MODULES];
uint32_t balance_until; /* physics tick at which the mask is cleared, 0 = no expiry */

/* The latched record encoded for READ_ALL, kept beside `lat` so the interrupt path can append
 * it without display_mutex (the RX thread refreshes both on SNAPSHOT). */
static uint8_t rec_bytes[CHAIN_RECORD_MAX];
static uint8_t rec_len;
static bool f4_up_logged;
static bool f5_n1_done;
static bool f8_n2_done;
static bool f9_n2_done;

/* One frame line, formatted by hand: this runs in the UART receive interrupt, and snprintk
 * there costs long enough to push a forwarded frame past its hold when it lands on the
 * deadline. */
void log_frame(const char *dir, uint8_t line, uint32_t t_us, const uint8_t *f, size_t len)
{
	static const char hex[] = "0123456789abcdef";
	char text[192];
	char num[10];
	size_t k = 0;
	size_t n = 0;

	for (const char *p = dir; *p != '\0' && k < sizeof(text) - 3; p++) {
		text[k++] = *p;
	}
	text[k++] = ' ';
	for (const char *p = line_name[line]; *p != '\0' && k < sizeof(text) - 3; p++) {
		text[k++] = *p;
	}
	text[k++] = ' ';
	text[k++] = 't';
	text[k++] = '_';
	text[k++] = 'u';
	text[k++] = 's';
	text[k++] = '=';
	do {
		num[n++] = (char)('0' + t_us % 10u);
		t_us /= 10u;
	} while (t_us != 0u);
	while (n > 0 && k < sizeof(text) - 3) {
		text[k++] = num[--n];
	}
	text[k++] = ' ';
	for (size_t i = 0; i < len && k < sizeof(text) - 3; i++) {
		text[k++] = hex[f[i] >> 4];
		text[k++] = hex[f[i] & 0x0Fu];
	}
	text[k] = '\0';
	log_line(text);
}

static void log_bad_frame(int err)
{
	static const char *const name[CHAIN_ERR_COUNT] = {"SYNC", "SHORT", "LEN", "CRC"};
	char text[32];

	snprintk(text, sizeof(text), "BAD_FRAME %s", name[-err - 1]);
	log_line(text);
}

static void send_bytes(uint8_t line, bool hold, uint32_t rx_us, uint8_t cmd, uint8_t addr,
		       const uint8_t *payload, size_t n)
{
	uint8_t f[CHAIN_MAX_FRAME];
	size_t len = chain_frame_build(cmd, addr, payload, n, f);

	tx_put(line, hold, rx_us, f, len);
}

/* An answer from this CMU: 0x80 | cmd with this CMU's address. */
static void send_response(uint8_t cmd, const uint8_t *payload, size_t n)
{
	send_bytes(LINE_UP, false, 0u, (uint8_t)(0x80u | cmd), node_addr, payload, n);
}

/* An error response: 0xC0 | cmd with one error byte. */
static void send_error(uint8_t cmd, uint8_t code)
{
	send_bytes(LINE_UP, false, 0u, (uint8_t)(0xC0u | cmd), node_addr, &code, 1);
}

void log_balance(uint8_t state, const uint8_t *masks)
{
	char text[64];

	snprintk(text, sizeof(text), "BALANCE state=%u masks=%02x %02x %02x %02x", state, masks[0],
		 masks[1], masks[2], masks[3]);
	log_line(text);
}

static bool is_answer(uint8_t cmd)
{
	return (cmd & 0x80u) != 0;
}

/* An answer from below (RX thread): READ_ALL (0x83) is forwarded with this CMU's record
 * appended by chain_interrupt; everything else is forwarded there too. */
static void answer_from_below(const struct chain_frame *fr)
{
	(void)fr;
}

/* SET_BALANCE (RX thread): mask (4 bits) and duration in units of 0.1 pack minute (1 byte), sent to one
 * module. Every CMU that hears it keeps the same global view; the addressed module bleeds.
 * More than two bits set is the module's thermal limit: masks off, answer 0xC5, 0x02. */
static void balance_command(const struct chain_frame *fr)
{
	uint8_t mask;
	uint8_t duration;
	uint8_t rsp[2];

	if (fr->payload_len != 2) {
		if (fr->addr == node_addr) {
			send_error(fr->cmd, ERR_BAD_PAYLOAD);
		}
		return;
	}
	mask = fr->payload[0] & 0x0Fu;
	duration = fr->payload[1];
	/* The physics thread logs and steps the applied mask under display_mutex; take the same
	 * lock so a SET_BALANCE cannot change the mask between the BLEED log line and pack_step. */
	k_mutex_lock(&display_mutex, K_FOREVER);
	if (__builtin_popcount(mask) > 2) {
		memset(balance_masks, 0, sizeof(balance_masks));
		balance_until = 0;
		pack_inputs.bleed_mask[node_mod] = 0;
		log_balance(0, balance_masks);
		if (fr->addr == node_addr) {
			send_error(fr->cmd, ERR_BALANCE_LIMIT);
		}
		k_mutex_unlock(&display_mutex);
		return;
	}
	if (fr->addr >= 1 && fr->addr <= PACK_MODULES) {
		balance_masks[fr->addr - 1] = mask;
	}
	balance_until = duration == 0 ? 0u : pack_state.tick + (uint32_t)duration * PACK_STEPS_PER_10MIN;
	log_balance(1, balance_masks);
	if (fr->addr == node_addr) {
		pack_inputs.bleed_mask[node_mod] = mask;
		rsp[0] = mask;
		rsp[1] = duration;
		send_response(fr->cmd, rsp, 2);
	}
	k_mutex_unlock(&display_mutex);
}

static bool f9_skip_snapshot(uint32_t rx_us);

/* The commands the RX thread acts on; chain_interrupt forwards the frames and answers the rest. */
static void command(const struct chain_frame *fr, uint32_t rx_us)
{
	uint8_t rsp[CHAIN_RECORD_MAX];

	switch (fr->cmd) {
	case CHAIN_CMD_SNAPSHOT:
		if (f9_skip_snapshot(rx_us)) {
			break;
		}
		latch_snapshot();
		/* Refresh the latch copy the ISR appends to READ_ALL answers on every CMU. */
		rec_len = (uint8_t)record_encode_latch(node_mod == 0, rec_bytes);
		break;
	case CHAIN_CMD_READ_ALL:
		if (is_last) {
			uint8_t frame[CHAIN_MAX_FRAME];
			size_t n = record_encode_latch(node_mod == 0, rsp);

			if (f5_corrupt_now(rx_us)) {
				f5_corrupt_record(rsp, n);
			}
			n = chain_frame_build((uint8_t)(0x80u | fr->cmd), node_addr, rsp, n, frame);
			tx_put(LINE_UP, false, 0u, frame, n);
		}
		break;
	case CHAIN_CMD_READ_ONE:
		if (fr->addr == node_addr) {
			send_response(fr->cmd, rsp, record_encode_latch(node_mod == 0, rsp));
		}
		break;
	case CHAIN_CMD_SET_BALANCE:
		balance_command(fr);
		break;
	default:
		break;
	}
}

void chain_handle_queued(uint8_t line, size_t len, const uint8_t *f, uint32_t rx_us)
{
	struct chain_frame fr;

	if (chain_frame_parse(f, len, &fr) != 0) {
		return;
	}
	if (line == LINE_DOWN) {
		answer_from_below(&fr);
	} else {
		command(&fr, rx_us);
	}
}

/* F9: module 2 misses one SNAPSHOT (the first after stimulus.f9_after_us), so it answers the READ_ALL of
 * that slot with its previous seq and old latched data. */
static bool f9_skip_snapshot(uint32_t rx_us)
{
	if (node_index != 2u || f9_n2_done || rx_us <= stimulus.f9_after_us) {
		return false;
	}
	f9_n2_done = true;
	{
		char text[48];

		snprintk(text, sizeof(text), "FAULT F9 t=%u", rx_us);
		log_line(text);
	}
	return true;
}

/* F8: drop the first READ_ALL answer n2 forwards up after F5's bad record and stimulus.f8_after_us. The
 * BMU must retry the READ_ALL once on timeout; the retry succeeds. */
static bool f8_drop_answer(const uint8_t *payload, uint32_t rx_us)
{
	static bool f5_passed;

	if (node_index != 2u || f8_n2_done) {
		return false;
	}
	if (F5_IN_ANSWER(payload)) {
		f5_passed = true;
		return false;
	}
	if (!f5_passed || rx_us <= stimulus.f8_after_us) {
		return false;
	}
	f8_n2_done = true;
	{
		char text[48];

		snprintk(text, sizeof(text), "FAULT F8 t=%u", rx_us);
		log_line(text);
	}
	return true;
}

/* F5: flip the last CRC byte of the answer that carries n4's bad record, so the bad frame reaches
 * the BMU on the last trusted hop instead of being dropped by n3. */
static bool f5_last_hop_crc(const uint8_t *payload, uint8_t *frame, size_t len)
{
	if (node_index != 1u || f5_n1_done || !F5_IN_ANSWER(payload) || len < CHAIN_OVERHEAD) {
		return false;
	}
	f5_n1_done = true;
	frame[len - 1u] ^= 0x5Au;
	return true;
}

/* The interrupt path: forward the frame or answer it if no mutex is needed. The RX thread
 * also runs command() for the frames it handles (latch, record encode, balance view). */
bool chain_interrupt(uint8_t line, const uint8_t *f, size_t len, uint32_t rx_us)
{
	struct chain_frame fr;
	bool forward_down = false;
	bool thread_needed = false;

	if (chain_frame_parse(f, len, &fr) != 0) {
		return false;
	}
	if (line == LINE_DOWN) {
		if (!is_answer(fr.cmd)) {
			return false;
		}
		/* An answer on its way back up: the frame this CMU received, with this CMU's record
		 * spliced in before the CRC for READ_ALL (0x83). Building it is a few hundred bytes
		 * of CRC on the CPU, so the millisecond is spent here, in the interrupt. */
		if (fr.cmd == (uint8_t)(0x80u | CHAIN_CMD_READ_ALL) && rec_len > 0 &&
		    fr.payload_len >= CHAIN_RECORD_LEN &&
		    fr.payload_len + rec_len <= CHAIN_MAX_PAYLOAD) {
			uint8_t payload[CHAIN_MAX_PAYLOAD];
			uint8_t out[CHAIN_MAX_FRAME];
			size_t n;

			if (f8_drop_answer(fr.payload, rx_us)) {
				return false;
			}
			memcpy(payload, fr.payload, fr.payload_len);
			memcpy(payload + fr.payload_len, rec_bytes, rec_len);
			n = chain_frame_build(fr.cmd, fr.addr, payload, fr.payload_len + rec_len, out);
			f5_last_hop_crc(payload, out, n);
			tx_put(LINE_UP, true, rx_us, out, n);
		} else {
			/* Already one whole frame on the wire: forward the bytes untouched. */
			tx_put(LINE_UP, true, rx_us, f, len);
		}
		return false;
	}

	if (fr.cmd == CHAIN_CMD_AUTO_ADDRESS) {
		if (node_addr == 0 && fr.payload_len == 1) {
			node_addr = fr.payload[0];
			log_line("ADDRESSED");
			if (is_last) {
				uint8_t rsp[1] = {node_addr};

				send_response(fr.cmd, rsp, 1);
			} else {
				uint8_t payload[1] = {(uint8_t)(fr.payload[0] + 1u)};

				send_bytes(LINE_DOWN, true, rx_us, fr.cmd, 0, payload, 1);
			}
		}
		return false;
	}

	if (fr.cmd == CHAIN_CMD_PING) {
		if (fr.addr == node_addr) {
			if (fr.payload_len == 1) {
				uint8_t rsp[1] = {(uint8_t)(fr.payload[0] + 1u)};

				send_response(fr.cmd, rsp, 1);
			} else {
				send_error(fr.cmd, ERR_BAD_PAYLOAD);
			}
		} else if (!is_last) {
			if (fr.payload_len == 1) {
				uint8_t payload[1] = {(uint8_t)(fr.payload[0] + 1u)};

				send_bytes(LINE_DOWN, true, rx_us, fr.cmd, fr.addr, payload, 1);
			} else {
				send_bytes(LINE_DOWN, true, rx_us, fr.cmd, fr.addr, fr.payload,
					   fr.payload_len);
			}
		} else {
			send_error(fr.cmd, ERR_NOT_ADDRESSED);
		}
		return false;
	}

	/* Every other command travels down unless it is addressed here (READ_ONE) or this is the
	 * end of the chain (READ_ALL). SET_BALANCE is a broadcast that travels on past its target. */
	if (!is_last && !(fr.cmd == CHAIN_CMD_READ_ONE && fr.addr == node_addr)) {
		if (f == asm_[LINE_UP].buf) {
			tx_put(LINE_DOWN, true, rx_us, f, len); /* the frame as it arrived */
		} else {
			send_bytes(LINE_DOWN, true, rx_us, fr.cmd, fr.addr, fr.payload, fr.payload_len);
		}
		forward_down = true;
	}
	switch (fr.cmd) {
	case CHAIN_CMD_SNAPSHOT:
		thread_needed = true;
		break;
	case CHAIN_CMD_READ_ALL:
		if (is_last) {
			thread_needed = true; /* command() builds the answer (takes display_mutex) */
		}
		break;
	case CHAIN_CMD_READ_ONE:
		if (fr.addr == node_addr) {
			thread_needed = true;
		} else if (!forward_down) {
			send_error(fr.cmd, ERR_NOT_ADDRESSED);
		}
		break;
	case CHAIN_CMD_SET_BALANCE:
		thread_needed = true; /* every CMU keeps the global view; the addressed one bleeds */
		break;
	default:
		if (!forward_down) {
			send_error(fr.cmd, ERR_NOT_ADDRESSED);
		}
		break;
	}
	return thread_needed;
}

/* Where a buffered line ends: a full frame or the quiet gap after a broken one. */
static void line_closed(uint8_t line)
{
	size_t got = asm_[line].got;
	uint8_t copy[CHAIN_MAX_FRAME];
	struct chain_frame fr; /* chain_frame_parse fills it: a NULL would be written through */
	int err = chain_frame_parse(asm_[line].buf, got, &fr);
	uint32_t rx_t = now_us();

	asm_[line].got = 0;
	memcpy(copy, asm_[line].buf, got);
	if (line == LINE_UP && f4_drop_rx()) {
		if (!f4_up_logged) {
			char text[48];

			f4_up_logged = true;
			snprintk(text, sizeof(text), "FAULT F4 start t=%u", rx_t);
			log_line(text);
		}
		if (asm_[line].got == 0 && asm_[line].last_us + FRAME_GAP_US < rx_t) {
			asm_[line].last_us = rx_t;
		}
		return;
	}
	if (line == LINE_UP && f4_up_logged) {
		char text[48];

		f4_up_logged = false;
		snprintk(text, sizeof(text), "FAULT F4 end t=%u", rx_t);
		log_line(text);
	}
	log_frame("RX", line, rx_t, copy, got);
	if (err != 0) {
		log_bad_frame(err);
		return;
	}
	if (line == LINE_PHY) {
		struct phyrec r = {.n = (uint8_t)got};

		memcpy(r.d, copy, got);
		if (k_msgq_put(&phyq, &r, K_NO_WAIT) != 0) {
			printk("PHYQFULL\n");
		}
		return;
	}
	if (chain_interrupt(line, copy, got, rx_t)) {
		struct rxrec r = {.line = line, .n = (uint8_t)got, .rx_us = rx_t};

		memcpy(r.d, copy, got);
		if (k_msgq_put(&rxq, &r, K_NO_WAIT) != 0) {
			printk("RXQFULL\n");
		}
	}
}

/* One byte on a line, in the ISR. */
static void rx_byte(uint8_t line, uint8_t b)
{
	uint32_t t = now_us();

	if (asm_[line].got > 0 && t - asm_[line].last_us > FRAME_GAP_US) {
		line_closed(line);
	}
	asm_[line].last_us = t;
	if (asm_[line].got < sizeof(asm_[line].buf)) {
		asm_[line].buf[asm_[line].got++] = b;
	}
	if (asm_[line].got >= 4 && line != LINE_PHY) {
		size_t len = asm_[line].buf[1];

		/* len counts cmd, addr and payload: the whole frame is len + sync, len and two CRC bytes. */
		if (len >= CHAIN_MIN_LEN && len <= CHAIN_MAX_PAYLOAD &&
		    asm_[line].got >= len + 4u) {
			line_closed(line);
		}
	}
}

static void uart_isr(const struct device *dev, void *user_data)
{
	uint8_t line = (uint8_t)(uintptr_t)user_data;

	if (!uart_irq_update(dev) || !uart_irq_rx_ready(dev)) {
		return;
	}
	for (;;) {
		uint8_t b;
		int got = uart_fifo_read(dev, &b, 1);

		if (got <= 0) {
			break;
		}
		rx_byte(line, b);
	}
}

/* Called from the PHY thread's loop: a partial frame ends when the line goes quiet. */
void chain_poll(void)
{
	uint32_t t = now_us();

	for (uint8_t line = 0; line < LINE_PHY; line++) {
		if (asm_[line].got > 0 && t - asm_[line].last_us > FRAME_GAP_US) {
			line_closed(line);
		}
	}
}

int chain_init(void)
{
	for (uint8_t line = 0; line < LINE_COUNT; line++) {
		if (!device_is_ready(line_dev[line])) {
			printk("C NODEV %u\n", line);
			return -1;
		}
		if (uart_irq_callback_user_data_set(line_dev[line], uart_isr,
						    (void *)(uintptr_t)line) != 0) {
			printk("C NOIRQ %u\n", line);
			return -1;
		}
		uart_irq_rx_enable(line_dev[line]);
	}
	return 0;
}