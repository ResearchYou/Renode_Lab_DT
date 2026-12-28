/* TurnKeeper, level 2: keep the bus alive. Level 1's turn, and: make a lost token in our slot,
 * watch the successor and find a new one, poll for new masters, postpone slow answers, and carry
 * on alone.
 */
#include <turnkeeper.h>

#define ANSWER_US  26000	/* for the successor or a polled station to start */
#define TURN_US    20000	/* alone: between two turns */
#define POLL_EVERY 50		/* tokens between two polls for new masters */
#define ALONE_EVERY 9		/* alone: turns between two polls */

/* what we wait for when the bus says nothing */
static enum {
	IDLE,			/* the token is elsewhere: our slot for a lost one */
	TOKEN_SENT,		/* the successor to start */
	POLL_SENT,		/* the polled station to start */
	POLL_HEARD,		/* it started: its whole frame, or our slot */
	ALONE,			/* our own next turn */
} state;

static uint8_t self;
static uint8_t successor;	/* == self: we know of none */
static uint8_t polled;		/* the last address we polled */
static uint8_t gap_at;		/* the last address of the gap we polled */
static int search_from = -1;	/* looking for a successor: the first address asked */
static bool retried;		/* the token was sent a second time */
static unsigned int tokens;	/* since the last poll for new masters */
static unsigned int turns;	/* taken alone */
static int64_t since;		/* ticks: the last byte or frame on the bus */

struct asked { uint8_t src, point, tag; };

K_MSGQ_DEFINE(to_read, sizeof(struct asked), 4, 1);
K_MSGQ_DEFINE(to_send, sizeof(struct tk_msg), 4, 1);

static void send(uint8_t type, uint8_t dst, const uint8_t *data, size_t len)
{
	uint8_t frame[TK_MAX_DATA + 10];

	tk_bus_send(frame, tk_frame_build(frame, type, dst, self, data, len));
	since = k_uptime_ticks();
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

static void pass_token(bool again)
{
	retried = again;
	send(TK_TOKEN, successor, NULL, 0);
	state = TOKEN_SENT;
}

static void poll(uint8_t address)
{
	polled = address;
	send(TK_POLL, address, NULL, 0);
	state = POLL_SENT;
}

/* nobody there between us and the successor is in the ring: ask one of them now and then */
static bool in_gap(uint8_t a)
{
	return a != self && (a - self) % 16u < (successor - self) % 16u;
}

static void end_turn(void)
{
	if (++tokens >= POLL_EVERY) {
		uint8_t next = tk_next_address(gap_at, self);

		if (!in_gap(next)) {
			next = tk_next_address(self, self);
		}
		if (in_gap(next)) {
			tokens = 0;
			gap_at = next;
			poll(next);
			return;
		}
	}
	pass_token(false);
}

static void use_token(void)
{
	search_from = -1;
	send_queued();
	end_turn();
}

/* ask upwards from `from` until a station answers */
static void search(uint8_t from)
{
	successor = self;
	search_from = from;
	poll(from);
}

static void go_alone(void)
{
	search_from = -1;
	state = ALONE;
	since = k_uptime_ticks();
}

static void alone_turn(void)
{
	send_queued();
	if (++turns % ALONE_EVERY == 0) {
		gap_at = tk_next_address(gap_at, self);
		poll(gap_at);
		return;
	}
	go_alone();
}

static void successor_silent(void)
{
	if (!retried) {
		pass_token(true);
	} else {
		search(tk_next_address(successor, self));
	}
}

static void poll_unanswered(void)
{
	if (successor != self) {		/* a poll for new masters: carry on */
		pass_token(false);
	} else if (search_from < 0) {		/* a poll while alone */
		go_alone();
	} else if (tk_next_address(polled, self) != search_from) {
		poll(tk_next_address(polled, self));
	} else {				/* every address asked */
		gap_at = self;
		go_alone();
	}
}

static void silence(void)
{
	switch (state) {
	case TOKEN_SENT:
		successor_silent();
		break;
	case POLL_SENT:
		poll_unanswered();
		break;
	case ALONE:
		alone_turn();
		break;
	default:			/* the token is lost and this is our slot */
		search(tk_next_address(self, self));
		break;
	}
}

static k_timeout_t until_due(void)
{
	uint32_t us = state == ALONE ? TURN_US :
		      state == TOKEN_SENT || state == POLL_SENT ? ANSWER_US : tk_slot_us(self);

	return K_TIMEOUT_ABS_TICKS(since + k_us_to_ticks_ceil64(us));
}

/* a byte arrived: whoever we waited for has started */
static void heard(void)
{
	if (state == ALONE) {
		return;
	}
	if (state == TOKEN_SENT) {
		state = IDLE;
	} else if (state == POLL_SENT) {
		state = POLL_HEARD;
	}
	since = k_uptime_ticks();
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
	if (state == POLL_HEARD) {
		state = IDLE;
		if (f->type == TK_POLL_REPLY && f->dst == self) {
			successor = f->src;	/* the one that answered gets the token */
			search_from = -1;
			tokens = 0;
			pass_token(false);
			return;
		}
	}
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
	gap_at = self;
	since = k_uptime_ticks();
	for (;;) {
		if (tk_bus_get(&b, until_due())) {
			heard();
			if (tk_rx_byte(&rx, b.byte, b.t_us, &f)) {
				handle(&f);
			}
		} else {
			silence();
		}
	}
}
