/* Smoke firmware of MeterLink step 1: the meter policy of link.py's Node. Plain it follows both
 * levels well enough to pass every check; each switch is one mutant of SPEC section 6 by name:
 * stop_and_wait, rnr_as_rr, resend_oldest, t1_50ms, idle_from_connect. Not the reference.
 */
#include <string.h>

#include <meterlink.h>

#ifdef t1_50ms
#define T1_US 50000u
#else
#define T1_US 200000u
#endif
#define T_IDLE_US 2000000u

#ifdef rnr_as_rr
#define RNR_TAKEN_AS_RR 1
#else
#define RNR_TAKEN_AS_RR 0
#endif

#define OP_READ  0x01
#define OP_DATA  0x81

static uint8_t addr, window, maxi;
static uint8_t vs, va, vr;
static bool connected, busy;
static struct ml_rx rx;
static uint8_t req[128];
static size_t req_len;
static uint8_t msg[5 + ML_VALUE_MAX];
static size_t msg_len, off;
static uint8_t val[ML_VALUE_MAX];
static uint16_t sent_off[8];
static uint8_t sent_len[8];
static uint8_t txbuf[160];
static uint32_t t1_deadline, idle_deadline;
static bool t1_active, idle_active;

static bool is_i(uint8_t c)
{
	return (c & 1) == 0;
}

static bool is_s(uint8_t c)
{
	uint8_t k = c & 0x1F;

	return k == ML_RR || k == ML_RNR;
}

static uint8_t ctrl_i(uint8_t ns, uint8_t nr)
{
	return (uint8_t)(((nr & 7) << 5) | ((ns & 7) << 1));
}

static uint8_t ctrl_s(uint8_t kind, uint8_t nr)
{
	return (uint8_t)(((nr & 7) << 5) | kind);
}

static void out(uint8_t ctrl, const uint8_t *info, size_t len)
{
	size_t n = ml_build(txbuf, addr, ctrl, info, len);

	ml_send(txbuf, n);
}

static void start_t1(void)
{
	t1_active = true;
	t1_deadline = ml_now_us() + T1_US;
}

static void cancel_t1(void)
{
	t1_active = false;
}

static void reset_state(void)
{
	va = vs;
	off = 0;
	msg_len = 0;
	req_len = 0;
	busy = false;
	t1_active = false;
}

static void arm_idle(bool connecting)
{
#if defined(idle_from_connect)
	if (!connecting) {
		return;
	}
#else
	(void)connecting;
#endif
	idle_active = true;
	idle_deadline = ml_now_us() + T_IDLE_US;
}

static void send_again(void)
{
	uint8_t first = va, last = vs;

#ifdef resend_oldest
	last = (uint8_t)(first + 1);
#endif
	for (uint8_t k = first; k != last; k = (uint8_t)(k + 1)) {
		out(ctrl_i(k, vr), msg + sent_off[k & 7], sent_len[k & 7]);
	}
	start_t1();
}

static void expired(void)
{
	t1_active = false;
	if (busy || ((uint8_t)(vs - va) & 7) == 0) {
		return;
	}
	send_again();
}

static void acknowledge(uint8_t nr)
{
	uint8_t n = ml_acked(nr, va, vs);

	if (n == 0) {
		return;
	}
	va = (uint8_t)(va + n);
	t1_active = false;
	if (((uint8_t)(vs - va) & 7) != 0) {
		start_t1();
	}
}

static void pump(void)
{
	while (!busy && off < msg_len) {
#ifdef stop_and_wait
		uint8_t w = 1;
#else
		uint8_t w = window;
#endif
		if (!ml_may_send(vs, va, w)) {
			return;
		}
		size_t chunk = msg_len - off;

		if (chunk > maxi) {
			chunk = maxi;
		}
		sent_off[vs & 7] = (uint16_t)off;
		sent_len[vs & 7] = (uint8_t)chunk;
		out(ctrl_i(vs, vr), msg + off, chunk);
		vs = (uint8_t)(vs + 1);
		off += chunk;
		start_t1();
	}
}

static void handle_frame(const struct ml_frame *f)
{
	if (f->addr != addr) {
		return;
	}
	if (f->ctrl == ML_CONNECT && f->len == 2) {
		arm_idle(true);
		connected = true;
		window = f->info[0];
		maxi = f->info[1];
		vs = 0;
		vr = 0;
		reset_state();
		out(ML_ACCEPT, f->info, 2);
		return;
	}
	if (f->ctrl == ML_DISCONNECT) {
		connected = false;
		reset_state();
		out(ML_ACCEPT, NULL, 0);
		return;
	}
	if (!connected) {
		if (is_i(f->ctrl) || is_s(f->ctrl)) {
			out(ML_REFUSED, NULL, 0);
		}
		return;
	}
	arm_idle(false);
	if (is_s(f->ctrl)) {
		uint8_t kind = f->ctrl & 0x1F;

		acknowledge(f->ctrl >> 5);
		if (kind == ML_RNR && !RNR_TAKEN_AS_RR) {
			busy = true;
			cancel_t1();
		} else if (busy) {
			busy = false;
			if (((uint8_t)(vs - va) & 7) != 0) {
				send_again();
			}
		}
		pump();
	} else if (is_i(f->ctrl)) {
		uint8_t ns = (f->ctrl >> 1) & 7;

		acknowledge(f->ctrl >> 5);
		if (ns != (uint8_t)(vr & 7)) {
			out(ctrl_s(ML_RR, vr), NULL, 0);
			return;
		}
		vr = (uint8_t)(vr + 1);
		if (req_len + f->len <= sizeof(req)) {
			memcpy(req + req_len, f->info, f->len);
			req_len += f->len;
		}
		if (!(req_len >= 2 && req_len >= 2u + req[1])) {
			out(ctrl_s(ML_RR, vr), NULL, 0);
			return;
		}
		size_t mlen = req_len;

		req_len = 0;
		if (req[0] != OP_READ || mlen != 4) {
			return;
		}
		uint16_t reg = (uint16_t)(req[2] << 8 | req[3]);
		size_t n = ml_reg_read(reg, val, ML_VALUE_MAX);

		msg[0] = OP_DATA;
		msg[1] = (uint8_t)(reg >> 8);
		msg[2] = (uint8_t)(reg & 0xFF);
		msg[3] = (uint8_t)(n >> 8);
		msg[4] = (uint8_t)(n & 0xFF);
		if (n > 0) {
			memcpy(msg + 5, val, n);
		}
		msg_len = 5 + n;
		off = 0;
		pump();
	}
}

void ml_run(void)
{
	addr = ml_address();
	memset(&rx, 0, sizeof(rx));
	for (;;) {
		uint32_t now = ml_now_us();

		if (t1_active && (int32_t)(now - t1_deadline) >= 0) {
			expired();
		}
		if (idle_active && (int32_t)(now - idle_deadline) >= 0) {
			idle_active = false;
			connected = false;
			reset_state();
		}
		now = ml_now_us();
		uint32_t wait = 100000u;

		if (t1_active) {
			int32_t d = (int32_t)(t1_deadline - now);

			if (d < 0) {
				d = 0;
			}
			if ((uint32_t)d < wait) {
				wait = (uint32_t)d;
			}
		}
		if (idle_active) {
			int32_t d = (int32_t)(idle_deadline - now);

			if (d < 0) {
				d = 0;
			}
			if ((uint32_t)d < wait) {
				wait = (uint32_t)d;
			}
		}
		if (wait > 100000u) {
			wait = 100000u;
		}
		uint8_t b;
		struct ml_frame f;

		if (ml_byte_get(&b, wait)) {
			if (ml_rx_byte(&rx, b, &f)) {
				handle_frame(&f);
			}
		}
	}
}