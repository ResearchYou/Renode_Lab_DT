/* The CMU's own interrupt path (cmu/src/chain.c) on the host: the READ_ALL answers of three slots
 * go through n2 and n1 for a slot phase given in us, and the program prints what the BMU gets.
 *
 *     test_answers <phase us>  ->  per READ_ALL: "<t_us> none|good|bad <cell 1 of module 4>"
 *
 * A READ_ALL that brings no good answer is repeated once after 23 ms, as a BMU does.
 */
#include <stdio.h>
#include <stdlib.h>

#include <zephyr/kernel.h>

struct k_mutex {
	int unused;
};
struct k_msgq {
	int unused;
};
#define k_mutex_lock(m, t) (void)(m)
#define k_mutex_unlock(m) (void)(m)
#define k_msgq_put(q, r, t) ((void)(q), (void)(r), 0)
#define snprintk snprintf

#include "../cmu/src/chain.c"

uint8_t node_index, node_mod, node_addr;
bool is_last;
struct latch lat;
struct pack_inputs pack_inputs;
struct pack_state pack_state;
struct k_mutex display_mutex;
struct k_msgq txq, rxq, phyq, logq;
const struct device twin_dev_usart1, twin_dev_usart3, twin_dev_uart4;

static uint8_t sent[CHAIN_MAX_FRAME];
static size_t sent_len;
static uint64_t clock_us;

void tx_put(uint8_t line, bool hold, uint32_t rx_us, const uint8_t *d, size_t n)
{
	(void)line, (void)hold, (void)rx_us;
	memcpy(sent, d, n);
	sent_len = n;
}
void log_line(const char *text) { (void)text; }
int printk(const char *fmt, ...) { (void)fmt; return 0; }
uint64_t k_cycle_get_64(void) { return clock_us; }
void latch_snapshot(void) {}
size_t record_encode_latch(bool with_shunt, uint8_t *out) { (void)with_shunt, (void)out; return 0; }
void f5_corrupt_record(uint8_t *record, size_t len) { (void)record, (void)len; }
bool f5_corrupt_now(uint32_t rx_us) { (void)rx_us; return false; }
bool f4_drop_rx(void) { return false; }
int uart_irq_update(const struct device *d) { (void)d; return 0; }
int uart_irq_rx_ready(const struct device *d) { (void)d; return 0; }
int uart_fifo_read(const struct device *d, uint8_t *b, int n) { (void)d, (void)b, (void)n; return 0; }
void uart_irq_rx_enable(const struct device *d) { (void)d; }
int uart_irq_callback_user_data_set(const struct device *d, uart_irq_callback_user_data_t cb, void *u)
{
	(void)d, (void)cb, (void)u;
	return 0;
}

/* One READ_ALL sent at t: 1 good answer, 0 none, -1 bad CRC. */
static int read_all(uint32_t t)
{
	static bool f5_done;
	uint8_t rec[2 * CHAIN_RECORD_LEN] = {4, 9, 0x0F, 0x3C};
	uint8_t frame[CHAIN_MAX_FRAME];
	size_t n;

	if (!f5_done && t + 1000u > stimulus.f5_after_us) { /* n4, as in model.c */
		f5_done = true;
		rec[2] = (uint8_t)(F5_BAD_CELL_MV >> 8);
		rec[3] = (uint8_t)F5_BAD_CELL_MV;
	}
	rec[CHAIN_RECORD_LEN] = 3;
	n = chain_frame_build(0x83, 4, rec, sizeof(rec), frame);
	rec_len = CHAIN_RECORD_LEN;
	sent_len = 0;
	node_index = 2;
	chain_interrupt(LINE_DOWN, frame, n, t + 1500u);
	if (sent_len == 0) {
		printf("%u none 0\n", t);
		return 0;
	}
	memcpy(frame, sent, sent_len);
	n = sent_len;
	node_index = 1;
	rec_len = 4; /* any suffix: the payload limit is 64 bytes */
	chain_interrupt(LINE_DOWN, frame, n, t + 2000u);
	struct chain_frame got;
	int ok = chain_frame_parse(sent, sent_len, &got) == 0 ? 1 : -1;

	printf("%u %s %u\n", t, ok == 1 ? "good" : "bad", sent[6] << 8 | sent[7]);
	return ok;
}

int main(int argc, char **argv)
{
	uint32_t phase = argc > 1 ? (uint32_t)atoi(argv[1]) : 0;

	for (uint32_t t = 9900000u + phase; t < 10500000u; t += 100000u) {
		if (read_all(t) != 1) {
			read_all(t + 23000u);
		}
	}
	return 0;
}
