/* MeterLink meter level 2, design B: ml_run decodes and queues frames; a second thread owns the
 * association; two k_timers post silence and retransmission as events. Each information frame in
 * flight is remembered in a slot indexed by its S number, so a resend repeats exactly those. */
#include <string.h>
#include <meterlink.h>

#define SILENCE K_MSEC(2000)
#define RETRY_MS 200

enum what { FRAME, SILENT, OVERDUE };
struct event { enum what what; struct ml_frame frame; };
K_MSGQ_DEFINE(events, sizeof(struct event), 12, 4);

static void post(struct k_timer *t)
{
	static struct event e[2] = { { .what = SILENT }, { .what = OVERDUE } };
	int i = (int)(uintptr_t)k_timer_user_data_get(t);

	(void)k_msgq_put(&events, &e[i], K_NO_WAIT);
}
K_TIMER_DEFINE(quiet, post, NULL);
K_TIMER_DEFINE(retry, post, NULL);

struct slot { uint16_t from; uint8_t n; };

static struct link {
	bool up, paused, asked;
	unsigned int taken;		/* reader frames in order */
	uint8_t oldest, next;		/* S numbers 0..7 */
	uint8_t window, field;
	struct slot slot[8];
	uint16_t cut, total, reg;
	uint8_t body[5 + ML_VALUE_MAX];
	uint8_t rq[ML_INFO_MAX * 2];
	unsigned int rq_n;
	uint32_t timer_from;
} L;

static void put(uint8_t ctrl, const uint8_t *info, size_t len)
{
	static uint8_t wire[2 * ML_BODY_MAX + 2];

	ml_send(wire, ml_build(wire, ml_address(), ctrl, info, len));
}

static void arm(void)
{
	L.timer_from = ml_now_us();
	k_timer_start(&retry, K_MSEC(RETRY_MS), K_NO_WAIT);
}

static void send_slot(uint8_t s)
{
	put((uint8_t)((L.taken % 8) << 5 | s << 1), L.body + L.slot[s].from, L.slot[s].n);
	arm();
}

/* cut new frames while the window is open */
static bool fill(void)
{
	bool sent = false;

	if (!L.up || L.paused) {
		return false;
	}
	if (L.asked && L.cut == L.total && L.oldest == L.next) {
		uint8_t *b = L.body;
		size_t n = ml_reg_read(L.reg, b + 5, ML_VALUE_MAX);

		*b++ = 0x81;
		*b++ = L.reg >> 8;
		*b++ = L.reg & 0xFF;
		*b++ = n >> 8;
		*b = n & 0xFF;
		L.total = 5 + n;
		L.cut = 0;
		L.asked = false;
	}
	while (L.cut < L.total && ml_may_send(L.next, L.oldest, L.window)) {
		struct slot *s = &L.slot[L.next];

		s->from = L.cut;
		s->n = MIN(L.total - L.cut, L.field);
		L.cut += s->n;
		send_slot(L.next);
		L.next = (L.next + 1) % 8;
		sent = true;
	}
	return sent;
}

static void again(void)
{
	for (uint8_t s = L.oldest; s != L.next; s = (s + 1) % 8) {
		send_slot(s);
	}
}

static void acknowledged(uint8_t nr)
{
	uint8_t n = ml_acked(nr, L.oldest, L.next);

	if (n == 0) {
		return;
	}
	L.oldest = (L.oldest + n) % 8;
	if (L.oldest == L.next) {
		k_timer_stop(&retry);
	} else {
		arm();
	}
}

static void drop(void)
{
	k_timer_stop(&retry);
	memset(&L, 0, sizeof(L));
}

static void reader_frame(const struct ml_frame *f)
{
	bool is_info = (f->ctrl & 0x01) == 0;
	uint8_t kind = f->ctrl & 0x1F;

	k_timer_start(&quiet, SILENCE, K_NO_WAIT);
	if (f->ctrl == ML_DISCONNECT) {
		drop();
		put(ML_ACCEPT, NULL, 0);
		return;
	}
	if (f->ctrl == ML_CONNECT && f->len == 2) {
		drop();
		L.up = true;
		L.window = f->info[0];
		L.field = MIN(f->info[1], ML_INFO_MAX);
		put(ML_ACCEPT, f->info, f->len);
		return;
	}
	if (!is_info && kind != ML_RR && kind != ML_RNR) {
		return;
	}
	if (!L.up) {
		if (kind != ML_RNR || is_info) {
			put(ML_REFUSED, NULL, 0);
		}
		return;
	}
	acknowledged(f->ctrl >> 5);

	if (!is_info) {
		if (kind == ML_RNR) {
			L.paused = true;
			k_timer_stop(&retry);
			return;
		}
		if (L.paused) {
			L.paused = false;
			again();
		}
		(void)fill();
		return;
	}
	if (((f->ctrl >> 1) & 7u) == L.taken % 8) {
		L.taken++;
		if (L.rq_n + f->len > sizeof(L.rq)) {
			L.rq_n = 0;
		}
		memcpy(L.rq + L.rq_n, f->info, f->len);
		L.rq_n += f->len;
		if (L.rq_n >= 2 && L.rq_n >= 2u + L.rq[1]) {
			L.rq_n = 0;
			if (L.rq[0] == 0x01 && L.rq[1] == 2) {
				L.reg = (L.rq[2] << 8) | L.rq[3];
				L.asked = true;
			}
		}
	}
	if (!fill()) {
		put((L.taken % 8) << 5 | ML_RR, NULL, 0);
	}
}

static void protocol(void *a, void *b, void *c)
{
	static struct event e;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		(void)k_msgq_get(&events, &e, K_FOREVER);
		switch (e.what) {
		case FRAME:
			reader_frame(&e.frame);
			break;
		case SILENT:
			drop();
			break;
		case OVERDUE:
			/* an expiry queued before a restart is stale; a few ms of slack, the timer and
			 * ml_now_us() do not count the same way to the microsecond */
			if (L.up && !L.paused && L.oldest != L.next &&
			    ml_now_us() - L.timer_from >= (RETRY_MS - 5) * 1000u) {
				again();
			}
			break;
		}
	}
}

K_THREAD_STACK_DEFINE(protocol_stack, 4096);
static struct k_thread protocol_thread;

void ml_run(void)
{
	static struct ml_rx rx;
	static struct event e = { .what = FRAME };
	uint8_t byte;

	k_timer_user_data_set(&quiet, (void *)0);
	k_timer_user_data_set(&retry, (void *)1);
	k_thread_create(&protocol_thread, protocol_stack, K_THREAD_STACK_SIZEOF(protocol_stack),
			protocol, NULL, NULL, NULL, K_PRIO_PREEMPT(4), 0, K_NO_WAIT);
	while (true) {
		if (ml_byte_get(&byte, 1000000) && ml_rx_byte(&rx, byte, &e.frame) &&
		    e.frame.addr == ml_address()) {
			(void)k_msgq_put(&events, &e, K_FOREVER);
		}
	}
}
