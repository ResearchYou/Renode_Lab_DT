/* MeterLink meter, design B: ml_run only decodes and queues frames; a second thread owns the
 * association and does all sending; a k_timer posts the silence as an event. */
#include <meterlink.h>

#define SILENCE K_MSEC(2000)

struct event { bool silence; struct ml_frame frame; };
K_MSGQ_DEFINE(events, sizeof(struct event), 8, 4);

static void silent(struct k_timer *t)
{
	static struct event e = { .silence = true };

	ARG_UNUSED(t);
	(void)k_msgq_put(&events, &e, K_NO_WAIT);
}
K_TIMER_DEFINE(quiet, silent, NULL);

enum link { DOWN, UP };

/* the request is taken apart byte by byte, no message buffer */
struct request { unsigned int at; uint8_t op, len; uint16_t reg; };

/* true when this byte completes a message */
static bool take(struct request *q, uint8_t b)
{
	switch (q->at++) {
	case 0: q->op = b; q->reg = 0; return false;
	case 1: q->len = b; break;
	case 2: q->reg = b << 8; break;
	case 3: q->reg |= b; break;
	default: break;
	}
	return q->at >= 2u + q->len;
}

static void put(uint8_t ctrl, const uint8_t *info, size_t len)
{
	static uint8_t wire[2 * ML_BODY_MAX + 2];

	ml_send(wire, ml_build(wire, ml_address(), ctrl, info, len));
}

static void protocol(void *a, void *b, void *c)
{
	enum link link = DOWN;
	unsigned int rx_count = 0, tx_count = 0;
	struct request q = {0};
	static struct event e;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		(void)k_msgq_get(&events, &e, K_FOREVER);
		if (e.silence) {
			link = DOWN;
			continue;
		}
		const struct ml_frame *f = &e.frame;
		bool is_info = (f->ctrl & 0x01) == 0;

		k_timer_start(&quiet, SILENCE, K_NO_WAIT);
		if (f->ctrl == ML_DISCONNECT) {
			link = DOWN;
			put(ML_ACCEPT, NULL, 0);
			continue;
		}
		if (f->ctrl == ML_CONNECT && f->len == 2) {
			link = UP;
			rx_count = tx_count = 0;
			q.at = 0;
			put(ML_ACCEPT, f->info, f->len);
			continue;
		}
		if (!is_info && (f->ctrl & 0x1F) != ML_RR) {
			continue;
		}
		if (link == DOWN) {
			put(ML_REFUSED, NULL, 0);
			continue;
		}
		if (!is_info) {
			continue;
		}

		bool fresh = ((f->ctrl >> 1) & 7u) == rx_count % 8;
		bool whole = false;

		if (fresh) {
			rx_count++;
			for (int i = 0; i < f->len && !whole; i++) {
				whole = take(&q, f->info[i]);
			}
		}
		if (whole) {
			q.at = 0;
		}
		if (whole && q.op == 0x01 && q.len == 2) {
			uint8_t out[ML_INFO_MAX];
			uint8_t n = ml_reg_read(q.reg, &out[5], sizeof(out) - 5);

			out[0] = 0x81;
			out[1] = q.reg >> 8;
			out[2] = q.reg;
			out[3] = 0;
			out[4] = n;
			put((rx_count % 8) << 5 | (tx_count % 8) << 1, out, 5 + n);
			tx_count++;
		} else {
			put((rx_count % 8) << 5 | ML_RR, NULL, 0);
		}
	}
}

K_THREAD_STACK_DEFINE(protocol_stack, 4096);
static struct k_thread protocol_thread;

void ml_run(void)
{
	static struct ml_rx rx;
	static struct event e;
	uint8_t byte;

	k_thread_create(&protocol_thread, protocol_stack, K_THREAD_STACK_SIZEOF(protocol_stack),
			protocol, NULL, NULL, NULL, K_PRIO_PREEMPT(4), 0, K_NO_WAIT);
	while (true) {
		if (ml_byte_get(&byte, 1000000) && ml_rx_byte(&rx, byte, &e.frame) &&
		    e.frame.addr == ml_address()) {
			(void)k_msgq_put(&events, &e, K_FOREVER);
		}
	}
}
