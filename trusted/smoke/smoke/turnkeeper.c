/* Smoke firmware of TurnKeeper step 1: the spike's probe on the harness's interface. It follows
 * bus.py's policy so that the two can be compared. Not the reference.
 *
 * Switches (compile time, the mutants of SPEC section 6 by name): slot_late, no_retry, two_frames,
 * successor_unwatched, search_skips. Also SMOKE_LEVEL (1 or 2), SMOKE_WAIT_MS (the wait for a
 * successor or a polled station) and SMOKE_RELATIVE (waits as relative timeouts).
 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <string.h>

#include <turnkeeper.h>

#ifndef SMOKE_LEVEL
#define SMOKE_LEVEL 2
#endif
#ifndef SMOKE_WAIT_MS
#define SMOKE_WAIT_MS 26
#endif
#define RELATIVE   IS_ENABLED(SMOKE_RELATIVE)
#define TICK_US    500
#define NPOLL      50
#define SOLE_US    20000
#define SOLE_EVERY 9

enum state { IDLE, PASS, POLL };

struct slow { uint8_t src, point, seq; };

K_MSGQ_DEFINE(asked, sizeof(struct slow), 8, 1);
K_MSGQ_DEFINE(answers, sizeof(struct tk_msg), 8, 1);

extern uint32_t smoke_long_frames;
static uint32_t good_frames, for_me;

static uint8_t self, ns, poll_ptr;
static enum state state;
static bool heard, retried, sole_armed;
static int tokens, search_at = -1, rounds, sole_n;
static struct tk_rx rx;

/* the two waits: the silence since the last byte or frame, and (alone) the next turn */
static int64_t since_tick;
static int64_t sole_tick;

static void touched(void)
{
	since_tick = k_uptime_ticks();
}

static void count(struct k_timer *t)
{
	ARG_UNUSED(t);
	printk("CNT ms=%u good=%u mine=%u long=%u\n", k_uptime_get_32(), good_frames, for_me,
	       smoke_long_frames);
}
K_TIMER_DEFINE(counting, count, NULL);

static void tx(uint8_t type, uint8_t dst, const uint8_t *data, size_t len)
{
	uint8_t f[TK_MAX_DATA + 10];

	tk_bus_send(f, tk_frame_build(f, type, dst, self, data, len));
	touched();
}

static void answer(struct tk_msg *m, uint8_t src, uint8_t point, uint8_t seq)
{
	uint16_t v = tk_point_read(point);

	*m = (struct tk_msg){ .dst = src, .len = 5,
			      .data = { TK_OP_REPLY, point, seq, v >> 8, v & 0xFF } };
}

static void reader(void *a, void *b, void *c)
{
	struct slow s;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	for (;;) {
		struct tk_msg m;

		(void)k_msgq_get(&asked, &s, K_FOREVER);
		answer(&m, s.src, s.point, s.seq);
		(void)k_msgq_put(&answers, &m, K_NO_WAIT);
	}
}
/* two readers: two slow answers can be owed at once */
K_THREAD_DEFINE(reader_a, 1024, reader, NULL, NULL, NULL, K_PRIO_PREEMPT(5), 0, 0);
K_THREAD_DEFINE(reader_b, 1024, reader, NULL, NULL, NULL, K_PRIO_PREEMPT(5), 0, 0);

static bool send_data(void)
{
	struct tk_msg m;

	if (k_msgq_get(&answers, &m, K_NO_WAIT) != 0 && !tk_outbox_get(&m)) {
		return false;
	}
	tx(TK_DATA, m.dst, m.data, m.len);
	return true;
}

static void poll(uint8_t who)
{
	tx(TK_POLL, who, NULL, 0);
	state = POLL;
	heard = false;
}

static void pass_token(int sends)
{
	tx(TK_TOKEN, ns, NULL, 0);
	retried = sends > 1;
	if (SMOKE_LEVEL >= 2 && !IS_ENABLED(successor_unwatched)) {
		state = PASS;
	}
}

static void sole_wait(void)
{
	sole_n++;
	sole_armed = true;
	sole_tick = k_uptime_ticks() + DIV_ROUND_UP(SOLE_US, TICK_US);
}

static void sole_turn(void)
{
	sole_armed = false;
	(void)send_data();
	if (sole_n % SOLE_EVERY == 0) {
		poll_ptr = tk_next_address(poll_ptr, self);
		search_at = -1;
		poll(poll_ptr);
		return;
	}
	sole_wait();
}

/* the next address of the gap between us and the successor, after poll_ptr */
static int next_in_gap(void)
{
	uint8_t first = tk_next_address(self, self);
	bool after = false;

	if (first == ns) {
		return -1;
	}
	for (uint8_t a = first; a != ns; a = tk_next_address(a, self)) {
		if (after) {
			return a;
		}
		after = (a == poll_ptr);
		if (ns == self && tk_next_address(a, self) == first) {
			break;
		}
	}
	return first;
}

static void done(void)
{
	int gap;

	if (SMOKE_LEVEL < 2) {
		pass_token(1);
		return;
	}
	tokens++;
	gap = next_in_gap();
	if (tokens >= NPOLL && gap >= 0) {
		tokens = 0;
		poll_ptr = gap;
		poll(poll_ptr);
		return;
	}
	pass_token(1);
}

static void use_token(void)
{
	if (send_data() && IS_ENABLED(two_frames)) {
		(void)send_data();
	}
	done();
}

static void request(uint8_t src, uint8_t point, uint8_t seq)
{
	if (SMOKE_LEVEL >= 2 && point >= TK_SLOW_POINT) {
		struct slow s = { src, point, seq };

		tx(TK_POSTPONED, src, NULL, 0);
		(void)k_msgq_put(&asked, &s, K_NO_WAIT);
	} else {
		struct tk_msg m;

		answer(&m, src, point, seq);
		tx(TK_DATA, m.dst, m.data, m.len);
	}
}

static void frame(const struct tk_frame *f)
{
	bool mine = f->dst == self;

	good_frames++;
	for_me += mine;
	if (state == POLL) {
		state = IDLE;
		if (f->type == TK_POLL_REPLY && mine) {
			ns = f->src;
			search_at = -1;
			tokens = 0;
			sole_armed = false;
			pass_token(1);
			return;
		}
	}
	if (!mine) {
		return;
	}
	if (f->type == TK_POLL) {
		tx(TK_POLL_REPLY, f->src, NULL, 0);
	} else if (f->type == TK_TOKEN) {
		sole_armed = false;
		use_token();
	} else if (f->type == TK_REQUEST && f->len == 3 && f->data[0] == TK_OP_READ) {
		request(f->src, f->data[1], f->data[2]);
	}
}

/* the successor or the polled station did not start in time */
static void unused(void)
{
	uint8_t start;

	if (state == PASS) {
		int allowed = IS_ENABLED(no_retry) ? 0 : 1;
		int sent = retried ? 2 : 1;

		state = IDLE;
		if (sent <= allowed) {
			pass_token(2);
			return;
		}
		start = tk_next_address(ns, self);
		if (IS_ENABLED(search_skips)) {
			start = tk_next_address(start, self);
		}
		ns = self;
		search_at = start;
		rounds = 0;
		poll(start);
		return;
	}
	state = IDLE;
	if (ns != self) {				/* a maintenance poll: carry on */
		pass_token(1);
		return;
	}
	if (search_at < 0) {				/* alone: until the next turn */
		sole_wait();
		return;
	}
	start = tk_next_address(search_at, self);
	if (IS_ENABLED(search_skips)) {
		start = tk_next_address(start, self);
	}
	if (++rounds >= TK_MAX_MASTER) {
		rounds = 0;
		search_at = -1;
		poll_ptr = self;
		sole_wait();
		return;
	}
	search_at = start;
	poll(start);
}

static void lost_token(void)
{
	sole_armed = false;
	memset(&rx, 0, sizeof(rx));
	rounds = 0;
	ns = self;
	search_at = tk_next_address(self, self);
	poll(search_at);
}

/* false: nothing to wait for but a byte */
static bool deadline(uint32_t *us, int64_t *tick)
{
	if (state == PASS || (state == POLL && !heard)) {
		*us = SMOKE_WAIT_MS * 1000u;
	} else if (sole_armed) {
		*us = SOLE_US;
		*tick = sole_tick;
		return true;
	} else if (SMOKE_LEVEL >= 2) {
		*us = tk_slot_us(self) + (IS_ENABLED(slot_late) ? 10000 : 0);
	} else {
		return false;
	}
	*tick = since_tick + DIV_ROUND_UP(*us, TICK_US);
	return true;
}

void tk_run(void)
{
	self = tk_address();
	ns = tk_successor();
	poll_ptr = self;
	touched();
	k_timer_start(&counting, K_SECONDS(1), K_MSEC(500));
	for (;;) {
		struct tk_byte b;
		struct tk_frame f;
		uint32_t us = 0;
		int64_t tick = 0;
		k_timeout_t wait = K_FOREVER;

		if (deadline(&us, &tick)) {
			wait = RELATIVE ? K_USEC(us) : K_TIMEOUT_ABS_TICKS(tick);
		}
		if (tk_bus_get(&b, wait)) {
			touched();
			heard = true;
			if (state == PASS) {
				state = IDLE;
			}
			if (tk_rx_byte(&rx, b.byte, b.t_us, &f)) {
				frame(&f);
			}
		} else if (state == PASS || (state == POLL && !heard)) {
			unused();
		} else if (sole_armed) {
			sole_turn();
		} else {
			lost_token();
		}
	}
}
