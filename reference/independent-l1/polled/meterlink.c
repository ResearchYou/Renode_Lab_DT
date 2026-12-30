/* MeterLink meter, design C: polls the line every few ms, looks at the silence every 100 ms with a
 * countdown, says ready before it works out an answer, and puts an idle flag before each frame. */
#include <meterlink.h>

#define POLL_MS 5
#define THINK_MS 0
#define LOOK_US 100000u
#define SILENCE_LOOKS 20

static int looks_left;		/* 0 = no connection */
static uint8_t expect, mine;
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

static void reply(void)
{
	uint8_t value[ML_INFO_MAX - 5], info[ML_INFO_MAX];
	uint16_t reg = message[2] * 256 + message[3];
	size_t n = ml_reg_read(reg, value, sizeof(value));

	info[0] = 0x81;
	info[1] = message[2];
	info[2] = message[3];
	info[3] = n / 256;
	info[4] = n % 256;
	for (size_t i = 0; i < n; i++) {
		info[5 + i] = value[i];
	}
	frame_out((expect << 5) | (mine << 1), info, n + 5);
	mine = (mine + 1) % 8;
}

static void on_frame(const struct ml_frame *f)
{
	bool connected = looks_left > 0;

	if (connected) {
		looks_left = SILENCE_LOOKS;
	}
	switch (f->ctrl) {
	case ML_CONNECT:
		if (f->len != 2) {
			return;
		}
		looks_left = SILENCE_LOOKS;
		expect = mine = 0;
		have = 0;
		frame_out(ML_ACCEPT, f->info, 2);
		return;
	case ML_DISCONNECT:
		looks_left = 0;
		frame_out(ML_ACCEPT, NULL, 0);
		return;
	default:
		break;
	}
	if ((f->ctrl & 0x11) == 0x00) {		/* information */
		if (!connected) {
			frame_out(ML_REFUSED, NULL, 0);
			return;
		}
		if ((f->ctrl & 0x0E) != expect << 1) {
			ready();
			return;
		}
		expect = (expect + 1) % 8;
		for (int i = 0; i < f->len && have < (int)sizeof(message); i++) {
			message[have++] = f->info[i];
		}
		ready();
		if (have >= 2 && have >= 2 + message[1]) {
			if (message[0] == 1 && message[1] == 2) {
				reply();
			}
			have = 0;
		}
	} else if ((f->ctrl & 0x1F) == ML_RR && !connected) {
		frame_out(ML_REFUSED, NULL, 0);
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
				if (THINK_MS > 0) {
					k_msleep(THINK_MS);
				}
				on_frame(&f);
			}
		}
		if (ml_now_us() - looked >= LOOK_US) {
			looked += LOOK_US;
			if (looks_left > 0) {
				looks_left--;
			}
		}
		k_msleep(POLL_MS);
	}
}
