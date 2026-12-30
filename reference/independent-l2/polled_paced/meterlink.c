/* MeterLink meter level 2, design C: polls every 2 ms; one information frame every 4 ms while the
 * window is open; says ready before it answers; an idle flag before each frame; the silence is a
 * countdown of 100 ms looks; 250 ms retransmission. The window is two counters of frames of the
 * current answer (acknowledged, sent), the S number follows from them. */
#include <meterlink.h>

#define POLL_MS 2
#define PACE_US 4000u
#define RETRY_US 250000u
#define LOOK_US 100000u
#define SILENCE_LOOKS 20

static int looks_left;		/* 0 = no connection */
static int window, field;
static uint8_t expect;
static unsigned int done, out;	/* frames of this answer acknowledged, and sent */
static unsigned int frames;	/* frames the answer takes */
static unsigned int s_base;	/* S of the answer's first frame */
static bool held;		/* reader not ready */
static uint32_t timer, paced;
static int want = -1;		/* register asked for, not yet read */
static uint8_t answer[5 + ML_VALUE_MAX];
static size_t answer_len;
static uint8_t message[ML_INFO_MAX * 5];
static int have;

static void frame_out(uint8_t ctrl, const uint8_t *info, size_t len)
{
	static const uint8_t flag = ML_FLAG;
	uint8_t wire[2 * ML_BODY_MAX + 2];
	size_t n = ml_build(wire, ml_address(), ctrl, info, len);

	ml_send(&flag, 1);
	ml_send(wire, n);
}

static void ready(void)
{
	frame_out(ML_RR + (expect << 5), NULL, 0);
}

static void reset(void)
{
	expect = 0;
	done = out = frames = s_base = 0;
	held = false;
	want = -1;
	have = 0;
}

static bool may_go(void)
{
	return looks_left > 0 && !held && out < frames &&
	       ml_may_send((s_base + out) % 8, (s_base + done) % 8, window);
}

static void send_next(void)
{
	size_t at = (size_t)out * field;
	size_t n = answer_len - at;

	if (n > (size_t)field) {
		n = field;
	}
	frame_out((expect << 5) | (((s_base + out) % 8) << 1), answer + at, n);
	out++;
	timer = paced = ml_now_us();
}

static void start_answer(void)
{
	size_t n = ml_reg_read(want, answer + 5, ML_VALUE_MAX);

	answer[0] = 0x81;
	answer[1] = want / 256;
	answer[2] = want % 256;
	answer[3] = n / 256;
	answer[4] = n % 256;
	want = -1;
	answer_len = n + 5;
	s_base = (s_base + frames) % 8;
	frames = (answer_len + field - 1) / field;
	done = out = 0;
	send_next();
}

static void acknowledge(uint8_t nr)
{
	unsigned int n = ml_acked(nr, (s_base + done) % 8, (s_base + out) % 8);

	if (n > 0) {
		done += n;
		timer = ml_now_us();
	}
}

static void on_frame(const struct ml_frame *f)
{
	bool connected = looks_left > 0;
	bool information = (f->ctrl & 1) == 0;

	if (connected) {
		looks_left = SILENCE_LOOKS;
	}
	if (f->ctrl == ML_CONNECT) {
		if (f->len != 2) {
			return;
		}
		reset();
		looks_left = SILENCE_LOOKS;
		window = f->info[0];
		field = f->info[1] > ML_INFO_MAX ? ML_INFO_MAX : f->info[1];
		frame_out(ML_ACCEPT, f->info, 2);
		return;
	}
	if (f->ctrl == ML_DISCONNECT) {
		looks_left = 0;
		reset();
		frame_out(ML_ACCEPT, NULL, 0);
		return;
	}
	if (!information && (f->ctrl & 0x1F) != ML_RR && (f->ctrl & 0x1F) != ML_RNR) {
		return;
	}
	if (!connected) {
		if (information || (f->ctrl & 0x1F) == ML_RR) {
			frame_out(ML_REFUSED, NULL, 0);
		}
		return;
	}
	acknowledge(f->ctrl >> 5);
	if (information) {
		if (((f->ctrl >> 1) & 7) == expect) {
			expect = (expect + 1) % 8;
			for (int i = 0; i < f->len && have < (int)sizeof(message); i++) {
				message[have++] = f->info[i];
			}
			if (have >= 2 && have >= 2 + message[1]) {
				if (message[0] == 1 && message[1] == 2) {
					want = message[2] * 256 + message[3];
				}
				have = 0;
			}
		}
		ready();
	} else if ((f->ctrl & 0x1F) == ML_RNR) {
		held = true;
	} else if (held) {
		held = false;
		out = done;		/* everything from its R again */
		paced = ml_now_us() - PACE_US;
	}
}

void ml_run(void)
{
	static struct ml_rx rx;
	static struct ml_frame f;
	uint32_t looked = ml_now_us();
	uint8_t byte;

	for (;;) {
		while (ml_byte_get(&byte, 0)) {
			if (ml_rx_byte(&rx, byte, &f) && f.addr == ml_address()) {
				on_frame(&f);
			}
		}
		if (ml_now_us() - looked >= LOOK_US) {
			looked += LOOK_US;
			if (looks_left > 0 && --looks_left == 0) {
				reset();
			}
		}
		if (looks_left > 0 && !held && out > done && ml_now_us() - timer >= RETRY_US) {
			out = done;
			paced = ml_now_us() - PACE_US;
		}
		if (looks_left > 0 && !held && want >= 0 && done == frames) {
			start_answer();
		} else if (may_go() && ml_now_us() - paced >= PACE_US) {
			send_next();
		}
		k_msleep(POLL_MS);
	}
}
