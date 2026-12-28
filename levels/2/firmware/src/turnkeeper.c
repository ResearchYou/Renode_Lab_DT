/* TurnKeeper, level 1: take your turn. Answer a poll, answer a request, and with the token send
 * one queued report and pass the token on. Every other frame is not ours.
 */
#include <turnkeeper.h>

static uint8_t self;
static uint8_t successor;

struct asked { uint8_t src, point, tag; };

K_MSGQ_DEFINE(to_read, sizeof(struct asked), 4, 1);
K_MSGQ_DEFINE(to_send, sizeof(struct tk_msg), 4, 1);

static void send(uint8_t type, uint8_t dst, const uint8_t *data, size_t len)
{
	uint8_t frame[TK_MAX_DATA + 10];

	tk_bus_send(frame, tk_frame_build(frame, type, dst, self, data, len));
}

static void send_data(const struct tk_msg *m)
{
	send(TK_DATA, m->dst, m->data, m->len);
}

/* a point's value, read now, as the answer to a request */
static struct tk_msg value_of(uint8_t to, uint8_t point, uint8_t tag)
{
	uint16_t v = tk_point_read(point);

	return (struct tk_msg){ .dst = to, .len = 5,
				.data = { TK_OP_REPLY, point, tag, v >> 8, v & 0xFF } };
}

/* slow points are read away from the bus; two, so that two answers can be on their way */
static void reader(void *a, void *b, void *c)
{
	struct asked r;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	for (;;) {
		(void)k_msgq_get(&to_read, &r, K_FOREVER);

		struct tk_msg m = value_of(r.src, r.point, r.tag);

		(void)k_msgq_put(&to_send, &m, K_NO_WAIT);
	}
}
K_THREAD_DEFINE(reader_a, 1024, reader, NULL, NULL, NULL, K_PRIO_PREEMPT(5), 0, 0);
K_THREAD_DEFINE(reader_b, 1024, reader, NULL, NULL, NULL, K_PRIO_PREEMPT(5), 0, 0);

/* at most one data frame a token: a postponed answer first, else a queued report */
static void send_queued(void)
{
	struct tk_msg m;

	if (k_msgq_get(&to_send, &m, K_NO_WAIT) == 0 || tk_outbox_get(&m)) {
		send_data(&m);
	}
}

static void use_token(void)
{
	send_queued();
	send(TK_TOKEN, successor, NULL, 0);
}

static void request(const struct tk_frame *f)
{
	if (f->len != 3 || f->data[0] != TK_OP_READ) {
		return;
	}
	if (f->data[1] >= TK_SLOW_POINT) {
		struct asked r = { f->src, f->data[1], f->data[2] };

		send(TK_POSTPONED, f->src, NULL, 0);
		(void)k_msgq_put(&to_read, &r, K_NO_WAIT);
		return;
	}

	struct tk_msg m = value_of(f->src, f->data[1], f->data[2]);

	send_data(&m);
}

static void handle(const struct tk_frame *f)
{
	if (f->dst != self) {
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
		request(f);
		break;
	}
}

void tk_run(void)
{
	static struct tk_rx rx;
	struct tk_byte b;
	struct tk_frame f;

	self = tk_address();
	successor = tk_successor();
	for (;;) {
		(void)tk_bus_get(&b, K_FOREVER);
		if (tk_rx_byte(&rx, b.byte, b.t_us, &f)) {
			handle(&f);
		}
	}
}
