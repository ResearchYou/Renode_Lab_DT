/* MeterLink: the meter at level 1, "frames and answers" (reference).
 *
 * Connect and disconnect are accepted, a frame without a connection is refused, a request
 * is reassembled and answered in one information frame, damaged and foreign frames draw
 * nothing. Sequence numbers are modulo 8: R counts reader frames taken in order, S counts
 * this meter's information frames from the connect.
 */
#include <string.h>

#include <meterlink.h>

#define T_IDLE_US 2000000u
#define OP_READ  0x01
#define OP_DATA  0x81

static uint8_t addr;
/* TODO(level 2): keep the announced window and maximum field. */
/* TODO(level 2): keep the frames sent, their offsets, and the retransmission timer. */
/* TODO(level 2): an answer can be longer than 255 bytes; keep offsets wider than 8 bits. */
static uint8_t vs, vr;
static bool connected;
static struct ml_rx rx;
static uint8_t req[128];
static size_t req_len;
static uint8_t msg[5 + ML_VALUE_MAX];
static size_t msg_len;
static uint8_t txbuf[160];
static uint32_t idle_deadline;
static bool idle_active;

static bool is_i(uint8_t ctrl)
{
	return (ctrl & 1) == 0;
}

static bool is_s(uint8_t ctrl)
{
	uint8_t kind = ctrl & 0x1F;

	return kind == ML_RR || kind == ML_RNR;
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

static void arm_idle(void)
{
	idle_active = true;
	idle_deadline = ml_now_us() + T_IDLE_US;
}

static void handle_frame(const struct ml_frame *f)
{
	if (f->addr != addr) {
		return;
	}
	if (f->ctrl == ML_CONNECT && f->len == 2) {
		arm_idle();
		connected = true;
		vs = 0;
		vr = 0;
		req_len = 0;
		out(ML_ACCEPT, f->info, 2);
		return;
	}
	if (f->ctrl == ML_DISCONNECT) {
		connected = false;
		req_len = 0;
		out(ML_ACCEPT, NULL, 0);
		return;
	}
	if (!connected) {
		if (is_i(f->ctrl) || is_s(f->ctrl)) {
			out(ML_REFUSED, NULL, 0);
		}
		return;
	}
	arm_idle();
	if (is_s(f->ctrl)) {
		/* TODO(level 2): take its acknowledgement. */
		/* TODO(level 2): stop while not ready and send again at once when ready arrives. */
		return;
	}
	if (!is_i(f->ctrl)) {
		return;
	}
	uint8_t ns = (f->ctrl >> 1) & 7;

	/* TODO(level 2): take the acknowledgement in f->ctrl's N(R). */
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
	uint8_t val[ML_VALUE_MAX];
	size_t n = ml_reg_read(reg, val, sizeof(val));

	msg[0] = OP_DATA;
	msg[1] = (uint8_t)(reg >> 8);
	msg[2] = (uint8_t)(reg & 0xFF);
	msg[3] = (uint8_t)(n >> 8);
	msg[4] = (uint8_t)(n & 0xFF);
	if (n > 0) {
		memcpy(msg + 5, val, n);
	}
	msg_len = 5 + n;
	/* TODO(level 2): cut the answer into fields of at most the announced maximum. */
	/* TODO(level 2): send as much at once as the window allows. */
	size_t chunk = msg_len > ML_INFO_MAX ? ML_INFO_MAX : msg_len;

	out(ctrl_i(vs, vr), msg, chunk);
	vs = (uint8_t)(vs + 1);
	/* TODO(level 2): start the retransmission timer for this frame. */
}

void ml_run(void)
{
	addr = ml_address();
	memset(&rx, 0, sizeof(rx));
	for (;;) {
		uint32_t now = ml_now_us();

		if (idle_active && (int32_t)(now - idle_deadline) >= 0) {
			idle_active = false;
			connected = false;
			req_len = 0;
		}
		now = ml_now_us();
		uint32_t wait = 100000u;

		if (idle_active) {
			int32_t d = (int32_t)(idle_deadline - now);

			if (d < 0) {
				d = 0;
			}
			if ((uint32_t)d < wait) {
				wait = (uint32_t)d;
			}
		}
		uint8_t b;
		struct ml_frame f;

		/* TODO(level 2): send again when the retransmission timer runs out. */
		if (ml_byte_get(&b, wait)) {
			if (ml_rx_byte(&rx, b, &f)) {
				handle_frame(&f);
			}
		}
	}
}
