/* Written for the typed-line count of SPEC.md section 1; never compiled. */
/* ---- level 1: src/tk_frame.c (pure) ---- */
#include "turnkeeper.h"

uint8_t tk_header_crc(const uint8_t *p, size_t n)
{
	uint8_t crc = 0xFF;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int b = 0; b < 8; b++) {
			crc = (crc & 1) ? (crc >> 1) ^ 0x81 : crc >> 1;
		}
	}
	return crc;
}

uint16_t tk_data_crc(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int b = 0; b < 8; b++) {
			crc = (crc & 1) ? (crc >> 1) ^ 0x8408 : crc >> 1;
		}
	}
	return crc;
}

size_t tk_frame_build(uint8_t *f, uint8_t type, uint8_t dst, uint8_t src,
		      const uint8_t *data, size_t len)
{
	f[0] = 0x55;
	f[1] = 0xFF;
	f[2] = type;
	f[3] = dst;
	f[4] = src;
	f[5] = len >> 8;
	f[6] = len & 0xFF;
	f[7] = ~tk_header_crc(&f[2], 5);
	if (len == 0) {
		return 8;
	}
	memcpy(&f[8], data, len);
	uint16_t c = ~tk_data_crc(data, len);

	f[8 + len] = c & 0xFF;
	f[9 + len] = c >> 8;
	return len + 10;
}

bool tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out)
{
	if ((rx->have > 0 || rx->skip > 0) && t_us - rx->last_us > TK_DROP_US) {
		rx->have = 0;
		rx->skip = 0;
	}
	rx->last_us = t_us;
	if (rx->skip > 0) {
		rx->skip--;
		return false;
	}
	if (rx->have == 0 && byte != 0x55) {
		return false;
	}
	if (rx->have == 1 && byte != 0xFF) {
		rx->have = (byte == 0x55) ? 1 : 0;
		return false;
	}
	rx->buf[rx->have++] = byte;
	if (rx->have < 8) {
		return false;
	}
	size_t len = (rx->buf[5] << 8) | rx->buf[6];

	if (rx->have == 8) {
		if (tk_header_crc(&rx->buf[2], 6) != 0x55) {
			rx->have = 0;
			return false;
		}
		if (len > TK_MAX_DATA) {
			rx->have = 0;
			rx->skip = len + 2;
			return false;
		}
	}
	if (rx->have < (len ? len + 10 : 8)) {
		return false;
	}
	rx->have = 0;
	if (len && tk_data_crc(&rx->buf[8], len + 2) != 0xF0B8) {
		return false;
	}
	out->type = rx->buf[2];
	out->dst = rx->buf[3];
	out->src = rx->buf[4];
	out->len = len;
	memcpy(out->data, &rx->buf[8], len);
	return true;
}

/* ---- level 1: src/turnkeeper.c ---- */
#include <zephyr/kernel.h>
#include "turnkeeper.h"

static uint8_t ts, ns;
static struct tk_rx rx;

static void send(uint8_t type, uint8_t dst, const uint8_t *data, size_t len)
{
	uint8_t f[TK_MAX_DATA + 10];

	tk_bus_send(f, tk_frame_build(f, type, dst, ts, data, len));
}

static bool send_queued(void)
{
	struct tk_msg m;

	if (!tk_outbox_get(&m)) {
		return false;
	}
	send(TK_DATA, m.dst, m.data, m.len);
	return true;
}

static void use_token(void)
{
	(void)send_queued();
	send(TK_TOKEN, ns, NULL, 0);
}

static void answer(uint8_t dst, uint8_t point, uint8_t seq)
{
	int16_t v = tk_point_read(point);
	uint8_t d[5] = { TK_OP_REPLY, point, seq, (uint16_t)v >> 8, v & 0xFF };

	send(TK_DATA, dst, d, sizeof(d));
}

static void handle(const struct tk_frame *f)
{
	if (f->dst != ts) {
		return;
	}
	switch (f->type) {
	case TK_POLL:
		send(TK_POLL_REPLY, f->src, NULL, 0);
		break;
	case TK_TOKEN:
		use_token();
		break;
	case TK_REQUEST:
		if (f->len == 3 && f->data[0] == TK_OP_READ) {
			answer(f->src, f->data[1], f->data[2]);
		}
		break;
	}
}

void tk_run(void)
{
	struct tk_byte b;
	struct tk_frame f;

	ts = tk_address();
	ns = tk_successor();
	for (;;) {
		if (tk_bus_get(&b, K_FOREVER) && tk_rx_byte(&rx, b.byte, b.t_us, &f)) {
			handle(&f);
		}
	}
}

/* ---- level 2 adds: src/tk_frame.c ---- */
uint8_t tk_next_address(uint8_t a, uint8_t ts_)
{
	a = (a + 1) % (TK_MAX_MASTER + 1);
	return a == ts_ ? (a + 1) % (TK_MAX_MASTER + 1) : a;
}

uint32_t tk_slot_us(uint8_t ts_)
{
	return TK_NO_TOKEN_US + ts_ * TK_SLOT_US;
}

/* ---- level 2 adds: src/turnkeeper.c (changed and new lines only) ---- */
enum state { IDLE, PASSED, POLLING, ALONE };
static enum state state;
static bool retried;
static int tokens, asked;
static uint8_t polled, gap_ptr;
struct job { uint8_t dst, point, seq; };
K_MSGQ_DEFINE(slow_q, sizeof(struct job), 4, 1);
K_MSGQ_DEFINE(done_q, sizeof(struct tk_msg), 4, 1);

static void reader(void *a, void *b, void *c)
{
	struct job j;

	for (;;) {
		k_msgq_get(&slow_q, &j, K_FOREVER);
		int16_t v = tk_point_read(j.point);
		struct tk_msg m = { .dst = j.dst, .len = 5,
			.data = { TK_OP_REPLY, j.point, j.seq, (uint16_t)v >> 8, v & 0xFF } };

		k_msgq_put(&done_q, &m, K_NO_WAIT);
	}
}
K_THREAD_DEFINE(reader_id, 1024, reader, NULL, NULL, NULL, 8, 0, 0);

static bool send_queued_l2(void)
{
	struct tk_msg m;

	if (k_msgq_get(&done_q, &m, K_NO_WAIT) != 0 && !tk_outbox_get(&m)) {
		return false;
	}
	send(TK_DATA, m.dst, m.data, m.len);
	return true;
}

static void pass_token(bool again)
{
	send(TK_TOKEN, ns, NULL, 0);
	retried = again;
	state = PASSED;
}

static void poll(uint8_t who)
{
	polled = who;
	send(TK_POLL, who, NULL, 0);
	state = POLLING;
}

static uint8_t next_in_gap(void)
{
	gap_ptr = tk_next_address(gap_ptr, ts);
	if (gap_ptr == ns) {
		gap_ptr = tk_next_address(ts, ts);
	}
	return gap_ptr;
}

static void use_token_l2(void)
{
	(void)send_queued_l2();
	if (++tokens >= TK_POLL_EVERY && tk_next_address(ts, ts) != ns) {
		tokens = 0;
		poll(next_in_gap());
		return;
	}
	pass_token(false);
}

static void search_from(uint8_t who)
{
	ns = ts;
	asked = 0;
	poll(who);
}

static void timed_out(void)
{
	switch (state) {
	case PASSED:
		if (!retried) {
			pass_token(true);
		} else {
			search_from(tk_next_address(ns, ts));
		}
		break;
	case POLLING:
		if (ns != ts) {
			pass_token(false);
		} else if (++asked < TK_MAX_MASTER) {
			poll(tk_next_address(polled, ts));
		} else {
			state = ALONE;
		}
		break;
	case ALONE:
		(void)send_queued_l2();
		gap_ptr = tk_next_address(gap_ptr, ts);
		asked = TK_MAX_MASTER - 1;
		poll(gap_ptr);
		break;
	case IDLE:
		search_from(tk_next_address(ts, ts));
		break;
	}
}

static void handle_l2(const struct tk_frame *f)
{
	if (state == POLLING && f->type == TK_POLL_REPLY && f->dst == ts) {
		ns = f->src;
		tokens = 0;
		pass_token(false);
		return;
	}
	state = IDLE;
	if (f->dst == ts && f->type == TK_REQUEST && f->len == 3 && f->data[1] >= TK_SLOW_POINT) {
		struct job j = { f->src, f->data[1], f->data[2] };

		send(TK_POSTPONED, f->src, NULL, 0);
		k_msgq_put(&slow_q, &j, K_NO_WAIT);
		return;
	}
	handle(f);
}

static k_timeout_t silence_left(uint32_t last_us)
{
	uint32_t wait = state == ALONE ? TK_ALONE_US :
			state == IDLE ? tk_slot_us(ts) : TK_WAIT_US;
	uint32_t gone = tk_now_us() - last_us;

	return K_USEC(gone < wait ? wait - gone : 0);
}

void tk_run_l2(void)
{
	struct tk_byte b;
	struct tk_frame f;
	uint32_t last = tk_now_us();

	ts = tk_address();
	ns = tk_successor();
	gap_ptr = ts;
	for (;;) {
		if (!tk_bus_get(&b, silence_left(last))) {
			timed_out();
			last = tk_now_us();
			continue;
		}
		last = b.t_us;
		if (state == PASSED) {
			state = IDLE;
		}
		if (tk_rx_byte(&rx, b.byte, b.t_us, &f)) {
			handle_l2(&f);
			last = tk_now_us();
		}
	}
}
