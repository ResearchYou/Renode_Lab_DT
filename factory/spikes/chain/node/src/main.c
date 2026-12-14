/*
 * VoltChain chain spike: one firmware for the six machines of SPEC section 2.
 *
 * Renode writes a role word to 0x080FC000 before the machine starts: bits 0-7 the node
 * (0 BMU, 1..4 CMU, 5 PDU), bits 8-11 the experiment (1..4). Links: USART3 is a CMU's
 * "up" line and the BMU's chain line, USART1 a CMU's "down" line and the BMU-PDU link,
 * UART4 the physics hub of n1..n5. USART2 is the log.
 *
 * E1/E3 chain: n0 sends (seq u16, hop u8, xor u8) down USART3 every 50 ms. A CMU forwards
 * a frame 200 us after it arrived (one-shot k_timer per line): from USART3 down on
 * USART1, from USART1 up on USART3; n4 answers up on USART3. Every hop adds 1 to `hop`,
 * so the frame is back at n0 with hop 7 (7 holds). E2: n5 sends (seq u32, 1234 i16, flags u8,
 * xor u8) on UART4 every 10 ms, n1..n4 receive. E4: E1 and E2 together plus a 100 ms
 * request (0x5A, seq u8) from n0 to n5 on USART1, answered at once with (0xA5, seq u8).
 *
 * No busy waits and no timer under 10 ms except the hop delay. Interrupts only queue:
 * frames go out from the TX thread, log lines from the log thread. One log line per
 * event, all stamped with k_cycle_get_64 of this machine:
 *   "<line> t_us=<t> <EV> <hex bytes>"   line 0 UART4, 1 USART1, 3 USART3;
 *   EV is TX (sent), RX (whole frame received) or SHORT (bytes of a cut frame);
 *   "T n<node> t_us=<t>" once a virtual second; "DROPPED <n>" for lost log lines.
 * Review rewrite of the bms-sp2b firmware (only USART3 listened, wrong directions).
 */
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

#define ROLE_ADDRESS 0x080FC000UL
#define HOP_DELAY_US 200
#define CHAIN_PERIOD_MS 50
#define PHYS_PERIOD_MS 10
#define PDU_PERIOD_MS 100
#define CHAIN_LEN 4
#define PHYS_LEN 8
#define PDU_LEN 2
#define PHYS_VALUE 1234
#define PDU_REQ 0x5A
#define PDU_RSP 0xA5
#define FRAME_MAX 8
#define GAP_US 1000 /* bytes after a longer pause start a new frame */

enum line { L_UART4, L_USART1, L_USART3, L_COUNT };
static const char line_digit[L_COUNT] = {'0', '1', '3'};
static const struct device *const line_dev[L_COUNT] = {
	DEVICE_DT_GET(DT_NODELABEL(uart4)),
	DEVICE_DT_GET(DT_NODELABEL(usart1)),
	DEVICE_DT_GET(DT_NODELABEL(usart3)),
};

enum ev { EV_TX, EV_RX, EV_SHORT, EV_T };
static const char *const ev_name[] = {"TX", "RX", "SHORT", "T"};

struct logrec {
	uint32_t t_us;
	uint8_t line;
	uint8_t ev;
	uint8_t n;
	uint8_t d[FRAME_MAX];
};

struct txrec {
	uint8_t line;
	uint8_t n;
	uint8_t d[FRAME_MAX];
};

K_MSGQ_DEFINE(logq, sizeof(struct logrec), 128, 4);
K_MSGQ_DEFINE(txq, sizeof(struct txrec), 16, 4);
static atomic_t log_lost;

struct rxstate {
	uint8_t buf[FRAME_MAX];
	uint8_t got;
	uint32_t last_us;
	/* the frame waiting for its hop delay and the line it leaves on */
	struct k_timer hop;
	uint8_t out_line;
	uint8_t pending[CHAIN_LEN];
};

static struct rxstate rx[L_COUNT];
static bool used[L_COUNT];
static uint8_t node;
static uint8_t exp_no;
static struct k_timer chain_timer, phys_timer, pdu_timer;

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void log_ev(uint8_t line, enum ev e, const uint8_t *d, uint8_t n)
{
	struct logrec r = {.t_us = now_us(), .line = line, .ev = (uint8_t)e, .n = n};

	if (n != 0) {
		memcpy(r.d, d, MIN(n, FRAME_MAX));
	}
	if (k_msgq_put(&logq, &r, K_NO_WAIT) != 0) {
		atomic_inc(&log_lost);
	}
}

static void send(uint8_t line, const uint8_t *d, uint8_t n)
{
	struct txrec t = {.line = line, .n = n};

	memcpy(t.d, d, n);
	if (k_msgq_put(&txq, &t, K_NO_WAIT) != 0) {
		log_ev(line_digit[line], EV_SHORT, d, 0); /* TX queue full: a frame lost */
	}
}

static uint8_t xor8(const uint8_t *d, size_t n)
{
	uint8_t x = 0;

	for (size_t i = 0; i < n; i++) {
		x ^= d[i];
	}
	return x;
}

static void tx_thread(void *a, void *b, void *c)
{
	struct txrec t;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_msgq_get(&txq, &t, K_FOREVER);
		log_ev(line_digit[t.line], EV_TX, t.d, t.n);
		for (uint8_t i = 0; i < t.n; i++) {
			uart_poll_out(line_dev[t.line], t.d[i]);
		}
	}
}

static void log_thread(void *a, void *b, void *c)
{
	struct logrec r;
	char s[64];

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		int k;
		atomic_val_t lost;

		k_msgq_get(&logq, &r, K_FOREVER);
		if (r.ev == EV_T) {
			k = snprintk(s, sizeof(s), "T n%u t_us=%u", node, r.t_us);
		} else {
			k = snprintk(s, sizeof(s), "%c t_us=%u %s", r.line, r.t_us, ev_name[r.ev]);
			for (uint8_t i = 0; i < r.n && k < (int)sizeof(s) - 4; i++) {
				k += snprintk(s + k, sizeof(s) - k, " %02x", r.d[i]);
			}
		}
		printk("%s\n", s);
		lost = atomic_set(&log_lost, 0);
		if (lost != 0) {
			printk("DROPPED %ld\n", (long)lost);
		}
	}
}

K_THREAD_DEFINE(tx_id, 1024, tx_thread, NULL, NULL, NULL, 2, 0, 0);
K_THREAD_DEFINE(log_id, 1536, log_thread, NULL, NULL, NULL, 8, 0, 0);

static uint8_t frame_len(int l)
{
	if (l == L_UART4) {
		return PHYS_LEN;
	}
	if (l == L_USART1 && (node == 0 || node == 5)) {
		return PDU_LEN;
	}
	return CHAIN_LEN;
}

/* A whole chain frame on `l`: which line it leaves on, or -1 if it ends here. */
static int chain_out(int l)
{
	if (node == 0) {
		return -1; /* back at the BMU: the round trip is its RX line */
	}
	if (node == 4) {
		return L_USART3; /* the last CMU answers up */
	}
	return l == L_USART3 ? L_USART1 : L_USART3;
}

static void hop_expired(struct k_timer *t)
{
	struct rxstate *r = CONTAINER_OF(t, struct rxstate, hop);

	send(r->out_line, r->pending, CHAIN_LEN);
}

static void on_frame(int l, const uint8_t *f, uint8_t n)
{
	int out;

	log_ev(line_digit[l], EV_RX, f, n);
	if (l == L_UART4) {
		return;
	}
	if (l == L_USART1 && node == 5) {
		uint8_t rsp[PDU_LEN] = {PDU_RSP, f[1]};

		send(L_USART1, rsp, PDU_LEN);
		return;
	}
	if (l == L_USART1 && node == 0) {
		return; /* the PDU's answer */
	}
	out = chain_out(l);
	if (out < 0) {
		return;
	}
	memcpy(rx[l].pending, f, CHAIN_LEN);
	rx[l].pending[2]++;
	rx[l].pending[3] = xor8(rx[l].pending, CHAIN_LEN - 1);
	rx[l].out_line = (uint8_t)out;
	k_timer_start(&rx[l].hop, K_USEC(HOP_DELAY_US), K_NO_WAIT);
}

static void isr(const struct device *dev, void *user)
{
	int l = (int)(uintptr_t)user;
	struct rxstate *r = &rx[l];
	uint8_t want = frame_len(l);
	uint8_t b;

	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint32_t t;

		if (uart_fifo_read(dev, &b, 1) != 1) {
			break;
		}
		t = now_us();
		if (r->got != 0 && t - r->last_us > GAP_US) {
			log_ev(line_digit[l], EV_SHORT, r->buf, r->got);
			r->got = 0;
		}
		r->last_us = t;
		r->buf[r->got++] = b;
		if (r->got == want) {
			r->got = 0;
			on_frame(l, r->buf, want);
		}
	}
}

static void chain_send(struct k_timer *t)
{
	static uint16_t seq;
	uint8_t f[CHAIN_LEN] = {(uint8_t)(seq >> 8), (uint8_t)seq, 0, 0};

	ARG_UNUSED(t);
	seq++;
	f[3] = xor8(f, CHAIN_LEN - 1);
	send(L_USART3, f, CHAIN_LEN);
}

static void phys_send(struct k_timer *t)
{
	static uint32_t seq;
	uint8_t f[PHYS_LEN] = {(uint8_t)(seq >> 24), (uint8_t)(seq >> 16), (uint8_t)(seq >> 8),
			       (uint8_t)seq, PHYS_VALUE >> 8, PHYS_VALUE & 0xFF, 0, 0};

	ARG_UNUSED(t);
	seq++;
	f[7] = xor8(f, PHYS_LEN - 1);
	send(L_UART4, f, PHYS_LEN);
}

static void pdu_send(struct k_timer *t)
{
	static uint8_t seq;
	uint8_t f[PDU_LEN] = {PDU_REQ, seq++};

	ARG_UNUSED(t);
	send(L_USART1, f, PDU_LEN);
}

static void use(int l)
{
	const struct uart_config cfg = {
		.baudrate = 115200,
		.parity = UART_CFG_PARITY_NONE,
		.stop_bits = UART_CFG_STOP_BITS_1,
		.data_bits = UART_CFG_DATA_BITS_8,
		.flow_ctrl = UART_CFG_FLOW_CTRL_NONE,
	};

	used[l] = true;
	if (!device_is_ready(line_dev[l])) {
		printk("C NOTREADY %c\n", line_digit[l]);
		return;
	}
	if (uart_configure(line_dev[l], &cfg) != 0) {
		printk("C NOFORMAT %c\n", line_digit[l]);
	}
	k_timer_init(&rx[l].hop, hop_expired, NULL);
	uart_irq_callback_user_data_set(line_dev[l], isr, (void *)(uintptr_t)l);
	uart_irq_rx_enable(line_dev[l]);
}

int main(void)
{
	uint32_t role;
	bool chain, phys;

	memcpy(&role, (const void *)ROLE_ADDRESS, sizeof(role));
	node = role & 0xFF;
	exp_no = (role >> 8) & 0x0F;
	chain = exp_no == 1 || exp_no == 3 || exp_no == 4;
	phys = exp_no == 2 || exp_no == 4;

	if (chain && node <= 4) {
		use(L_USART3);
	}
	if (chain && node >= 1 && node <= 3) {
		use(L_USART1);
	}
	if (exp_no == 4 && (node == 0 || node == 5)) {
		use(L_USART1);
	}
	if (phys && node >= 1) {
		use(L_UART4);
	}
	k_timer_init(&chain_timer, chain_send, NULL);
	k_timer_init(&phys_timer, phys_send, NULL);
	k_timer_init(&pdu_timer, pdu_send, NULL);
	if (chain && node == 0) {
		k_timer_start(&chain_timer, K_MSEC(CHAIN_PERIOD_MS), K_MSEC(CHAIN_PERIOD_MS));
	}
	if (phys && node == 5) {
		k_timer_start(&phys_timer, K_MSEC(PHYS_PERIOD_MS), K_MSEC(PHYS_PERIOD_MS));
	}
	if (exp_no == 4 && node == 0) {
		k_timer_start(&pdu_timer, K_MSEC(PDU_PERIOD_MS), K_MSEC(PDU_PERIOD_MS));
	}
	printk("C READY n%u exp=%u lines=%u%u%u\n", node, exp_no, used[L_UART4],
	       used[L_USART1], used[L_USART3]);
	while (true) {
		k_sleep(K_SECONDS(1));
		log_ev('T', EV_T, NULL, 0);
	}
	return 0;
}
